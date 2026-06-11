"""
auth.py — EASY WAY · Módulo de Autenticación
==========================================
Responsabilidades:
  - Leer y validar usuarios desde usuarios.xlsx
  - Verificar contraseñas con SHA-256 + salt
  - Gestionar sesión en st.session_state
  - Decoradores de control de acceso por rol

Seguridad implementada:
  - Contraseñas hasheadas con salt único por usuario (SHA-256)
  - Nunca se almacena la contraseña en texto plano
  - Tiempo de verificación constante (compare_digest) para evitar timing attacks
  - Sesión invalidada al cerrar sesión o al fallar 5 intentos consecutivos
  - El archivo usuarios.xlsx se lee solo en tiempo de login, no queda en memoria

NO usar para producción en internet sin HTTPS.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st


# ─────────────────────────────────────────────────────────────────────────────
# Constantes
# ─────────────────────────────────────────────────────────────────────────────

USERS_FILE     = Path(__file__).resolve().parent / "usuarios.xlsx"
SHEET_NAME     = "usuarios"
MAX_ATTEMPTS   = 5          # intentos fallidos antes de bloqueo temporal
LOCKOUT_SECS   = 60         # segundos de bloqueo tras MAX_ATTEMPTS

ROLE_SUPERVISOR = "supervisor"
ROLE_OPERADOR   = "operador"

# Privilegios por rol
PRIVILEGES: dict[str, set[str]] = {
    ROLE_SUPERVISOR: {
        "create_manual_label",   # crear etiqueta manual
        "import_file",           # importar desde archivo
        "view_batch",            # ver lote
        "delete_from_batch",     # borrar etiquetas del lote
        "clear_batch",           # limpiar lote completo
        "print_labels",          # enviar a impresora
        "manage_users",          # administrar usuarios (solo supervisor)
    },
    ROLE_OPERADOR: {
        "import_file",
        "view_batch",
        "print_labels",
    },
}


# ─────────────────────────────────────────────────────────────────────────────
# Modelo de usuario
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class User:
    username:      str
    role:          str
    full_name:     str
    privileges:    frozenset[str]

    @property
    def is_supervisor(self) -> bool:
        return self.role == ROLE_SUPERVISOR

    @property
    def is_operador(self) -> bool:
        return self.role == ROLE_OPERADOR

    def can(self, privilege: str) -> bool:
        return privilege in self.privileges


# ─────────────────────────────────────────────────────────────────────────────
# Hash helpers
# ─────────────────────────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    """Genera salt aleatorio y retorna 'salt:sha256(salt+password)'."""
    salt = secrets.token_hex(16)
    digest = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return f"{salt}:{digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """
    Verifica contraseña contra hash almacenado.
    Usa hmac.compare_digest para resistir timing attacks.
    """
    try:
        salt, expected = stored_hash.split(":", 1)
        actual = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


# ─────────────────────────────────────────────────────────────────────────────
# Lectura del archivo de usuarios
# ─────────────────────────────────────────────────────────────────────────────

def _load_users_df() -> pd.DataFrame | None:
    """Lee usuarios.xlsx. Retorna None si el archivo no existe o está corrupto."""
    if not USERS_FILE.exists():
        return None
    try:
        df = pd.read_excel(USERS_FILE, sheet_name=SHEET_NAME, dtype=str)
        df.columns = df.columns.str.strip().str.lower()
        # Normalizar columna activo
        df["activo"] = df["activo"].str.strip().str.lower().isin(["true", "1", "sí", "si", "yes"])
        return df
    except Exception:
        return None


def authenticate(username: str, password: str) -> User | None:
    """
    Busca el usuario en usuarios.xlsx y verifica la contraseña.
    Retorna un User si las credenciales son válidas y el usuario está activo.
    Retorna None en cualquier otro caso (sin revelar cuál campo falló).
    """
    df = _load_users_df()
    if df is None:
        return None

    mask = df["usuario"].str.strip().str.lower() == username.strip().lower()
    matches = df[mask]

    if matches.empty:
        # Pequeña espera constante para que el timing no revele si el usuario existe
        time.sleep(0.05)
        return None

    row = matches.iloc[0]

    if not row.get("activo", False):
        time.sleep(0.05)
        return None

    stored_hash = str(row["password_hash"]).strip()
    if not verify_password(password, stored_hash):
        time.sleep(0.05)
        return None

    role = str(row["rol"]).strip().lower()
    privs = frozenset(PRIVILEGES.get(role, set()))

    return User(
        username=str(row["usuario"]).strip(),
        role=role,
        full_name=str(row.get("nombre_completo", row["usuario"])).strip(),
        privileges=privs,
    )


def users_file_exists() -> bool:
    return USERS_FILE.exists()


# ─────────────────────────────────────────────────────────────────────────────
# Gestión de sesión
# ─────────────────────────────────────────────────────────────────────────────

def _init_auth_state() -> None:
    defaults = {
        "auth_user":      None,    # User | None
        "auth_attempts":  0,       # intentos fallidos consecutivos
        "auth_locked_until": 0.0,  # timestamp de desbloqueo
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def get_current_user() -> User | None:
    _init_auth_state()
    return st.session_state.get("auth_user")


def is_authenticated() -> bool:
    return get_current_user() is not None


def login(username: str, password: str) -> tuple[bool, str]:
    """
    Intenta autenticar al usuario.
    Retorna (True, "") si ok, (False, mensaje_error) si falla.
    """
    _init_auth_state()

    # Verificar bloqueo temporal
    if time.time() < st.session_state["auth_locked_until"]:
        remaining = int(st.session_state["auth_locked_until"] - time.time())
        return False, f"Demasiados intentos fallidos. Espera {remaining}s."

    if not users_file_exists():
        return False, "Archivo de usuarios no encontrado. Contacta al administrador."

    user = authenticate(username, password)

    if user is None:
        st.session_state["auth_attempts"] += 1
        if st.session_state["auth_attempts"] >= MAX_ATTEMPTS:
            st.session_state["auth_locked_until"] = time.time() + LOCKOUT_SECS
            st.session_state["auth_attempts"] = 0
            return False, f"Cuenta bloqueada temporalmente por {LOCKOUT_SECS}s."
        remaining = MAX_ATTEMPTS - st.session_state["auth_attempts"]
        return False, f"Usuario o contraseña incorrectos. ({remaining} intentos restantes)"

    # Éxito — guardar sesión y resetear contadores
    st.session_state["auth_user"]      = user
    st.session_state["auth_attempts"]  = 0
    st.session_state["auth_locked_until"] = 0.0
    return True, ""


def logout() -> None:
    """Cierra sesión y limpia el estado relevante."""
    keys_to_clear = ["auth_user", "auth_attempts", "auth_locked_until",
                     "label_batch", "active_module"]
    for k in keys_to_clear:
        st.session_state.pop(k, None)


# ─────────────────────────────────────────────────────────────────────────────
# Decorador / guard de acceso
# ─────────────────────────────────────────────────────────────────────────────

def require_auth() -> User:
    """
    Llama esto al inicio de cualquier página que requiera login.
    Si el usuario no está autenticado, detiene la ejecución y muestra login.
    Retorna el User actual si está autenticado.
    """
    _init_auth_state()
    user = get_current_user()
    if user is None:
        render_login_page()
        st.stop()
    return user


def require_privilege(privilege: str) -> None:
    """
    Verifica que el usuario actual tenga un privilegio específico.
    Si no, muestra error y detiene la ejecución del bloque.
    """
    user = get_current_user()
    if user is None or not user.can(privilege):
        st.error(" No tienes permiso para realizar esta acción.")
        st.stop()


# ─────────────────────────────────────────────────────────────────────────────
# Administración de usuarios (solo supervisores)
# ─────────────────────────────────────────────────────────────────────────────

def get_all_users() -> pd.DataFrame | None:
    """Retorna DataFrame de usuarios sin la columna de hash."""
    df = _load_users_df()
    if df is None:
        return None
    return df.drop(columns=["password_hash"], errors="ignore").copy()


def add_user(username: str, password: str, role: str, full_name: str, created_by: str) -> tuple[bool, str]:
    """Agrega un nuevo usuario al archivo Excel."""
    if role not in (ROLE_SUPERVISOR, ROLE_OPERADOR):
        return False, f"Rol '{role}' no válido."

    df = _load_users_df()
    if df is None:
        return False, "No se pudo leer el archivo de usuarios."

    if username.strip().lower() in df["usuario"].str.lower().values:
        return False, f"El usuario '{username}' ya existe."

    new_row = {
        "usuario":         username.strip().lower(),
        "rol":             role,
        "nombre_completo": full_name.strip(),
        "password_hash":   hash_password(password),
        "activo":          True,
        "creado_por":      created_by,
        "fecha_creacion":  datetime.now().strftime("%Y-%m-%d"),
    }

    new_df = pd.concat([df.assign(activo=df["activo"].astype(str)), pd.DataFrame([new_row])], ignore_index=True)
    try:
        _save_users_df(new_df)
        return True, f"Usuario '{username}' creado correctamente."
    except Exception as e:
        return False, f"Error al guardar: {e}"


def toggle_user_active(username: str, active: bool) -> tuple[bool, str]:
    """Activa o desactiva un usuario."""
    df = _load_users_df()
    if df is None:
        return False, "No se pudo leer el archivo."

    mask = df["usuario"].str.lower() == username.strip().lower()
    if not mask.any():
        return False, f"Usuario '{username}' no encontrado."

    df.loc[mask, "activo"] = str(active)
    try:
        _save_users_df(df)
        estado = "activado" if active else "desactivado"
        return True, f"Usuario '{username}' {estado}."
    except Exception as e:
        return False, f"Error: {e}"


def change_password(username: str, new_password: str) -> tuple[bool, str]:
    """Cambia la contraseña de un usuario."""
    df = _load_users_df()
    if df is None:
        return False, "No se pudo leer el archivo."

    mask = df["usuario"].str.lower() == username.strip().lower()
    if not mask.any():
        return False, f"Usuario '{username}' no encontrado."

    df.loc[mask, "password_hash"] = hash_password(new_password)
    try:
        _save_users_df(df)
        return True, f"Contraseña de '{username}' actualizada."
    except Exception as e:
        return False, f"Error: {e}"


def delete_user(username: str, requesting_user: str) -> tuple[bool, str]:
    """Elimina un usuario. No permite borrar el propio usuario."""
    if username.strip().lower() == requesting_user.strip().lower():
        return False, "No puedes eliminar tu propio usuario."

    df = _load_users_df()
    if df is None:
        return False, "No se pudo leer el archivo."

    mask = df["usuario"].str.lower() == username.strip().lower()
    if not mask.any():
        return False, f"Usuario '{username}' no encontrado."

    df = df[~mask].reset_index(drop=True)
    try:
        _save_users_df(df)
        return True, f"Usuario '{username}' eliminado."
    except Exception as e:
        return False, f"Error: {e}"


def _save_users_df(df: pd.DataFrame) -> None:
    """Guarda el DataFrame de regreso al Excel preservando la hoja de instrucciones."""
    from openpyxl import load_workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    # Cargar workbook existente para no perder la hoja de instrucciones
    if USERS_FILE.exists():
        wb = load_workbook(USERS_FILE)
        if "usuarios" in wb.sheetnames:
            del wb["usuarios"]
    else:
        import openpyxl
        wb = openpyxl.Workbook()
        if "Sheet" in wb.sheetnames:
            del wb["Sheet"]

    ws = wb.create_sheet("usuarios", 0)
    headers = ["usuario", "rol", "nombre_completo", "password_hash", "activo", "creado_por", "fecha_creacion"]

    # Asegurar columnas correctas
    for col in headers:
        if col not in df.columns:
            df[col] = ""

    ws.append(headers)
    for col_i, h in enumerate(headers, 1):
        cell = ws.cell(1, col_i)
        cell.font      = Font(bold=True, color="e8eaf0", name="Calibri", size=11)
        cell.fill      = PatternFill("solid", fgColor="1e2333")
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for _, row in df[headers].iterrows():
        ws.append([str(row[h]) for h in headers])

    widths = [16, 14, 28, 72, 9, 16, 18]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"

    wb.save(USERS_FILE)


# ─────────────────────────────────────────────────────────────────────────────
# UI — Página de Login
# ─────────────────────────────────────────────────────────────────────────────

def render_login_page() -> None:
    """Renderiza la pantalla de inicio de sesión estilo imagen de referencia."""
    from styles import APP_CSS

    st.markdown(APP_CSS, unsafe_allow_html=True)

    st.markdown("""
    <style>
    /* ── Fondo degradado azul en toda la pantalla ── */
    .stApp, .stApp > header, .block-container {
        background: linear-gradient(160deg, #5b9bd5 0%, #3a7abf 40%, #2a5fa0 100%) !important;
    }
    .block-container {
        padding: 0 !important;
        max-width: 100% !important;
    }

    /* ── Centrar todo en la pantalla ── */
    .login-outer {
        min-height: 100vh;
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 2rem 1rem;
    }

    /* ── Tarjeta contenedora ── */
    .login-card {
        width: 100%;
        max-width: 380px;
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 0;
    }

    /* ── Icono usuario SVG ── */
    .login-avatar {
        width: 90px;
        height: 90px;
        margin-bottom: 2.2rem;
        opacity: .85;
    }

    /* ── Etiqueta de campo ── */
    .login-label {
        width: 100%;
        font-size: .82rem;
        font-weight: 700;
        color: #e8f0fa !important;
        letter-spacing: .04em;
        margin-bottom: .35rem;
        text-transform: uppercase;
    }

    /* ── Campos de texto estilo flat azul ── */
    .stTextInput > div > div > input {
        background: rgba(30, 70, 130, 0.55) !important;
        border: none !important;
        border-radius: 6px !important;
        color: #ffffff !important;
        font-size: .95rem !important;
        padding: .75rem 1rem !important;
        box-shadow: none !important;
        caret-color: #fff;
    }
    .stTextInput > div > div > input::placeholder {
        color: rgba(255,255,255,.35) !important;
    }
    .stTextInput > div > div > input:focus {
        background: rgba(30, 70, 130, 0.75) !important;
        border: none !important;
        box-shadow: 0 0 0 2px rgba(255,255,255,.2) !important;
    }
    /* Quitar label nativo de Streamlit */
    .stTextInput > label { display: none !important; }

    /* ── Fila remember me / forgot ── */
    .login-row {
        width: 100%;
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin: .6rem 0 1.4rem;
    }
    .login-remember {
        display: flex;
        align-items: center;
        gap: .4rem;
        font-size: .78rem;
        color: rgba(255,255,255,.7) !important;
    }
    .login-remember input[type=checkbox] {
        width: 14px; height: 14px;
        accent-color: #5b9bd5;
    }
    .login-forgot {
        font-size: .78rem;
        color: rgba(255,255,255,.7) !important;
        text-decoration: none;
        cursor: pointer;
    }

    /* ── Botón LOGIN ── */
    .stButton > button {
        background: #1e3d6e !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 999px !important;
        font-size: 1rem !important;
        font-weight: 800 !important;
        letter-spacing: .12em !important;
        padding: .75rem 2.5rem !important;
        width: 100% !important;
        max-width: 220px !important;
        margin: 0 auto !important;
        display: block !important;
        box-shadow: 0 4px 18px rgba(0,0,0,.35) !important;
        transition: background .15s !important;
    }
    .stButton > button:hover {
        background: #163060 !important;
    }

    /* ── Chips de rol abajo ── */
    .login-roles {
        margin-top: 2rem;
        text-align: center;
        font-size: .72rem;
        color: rgba(255,255,255,.5) !important;
    }
    .chip-sup  {
        background: rgba(46,194,126,.2);
        color: #7ef5b8 !important;
        border: 1px solid rgba(46,194,126,.35);
        border-radius: 999px;
        padding: 2px 10px;
        font-weight: 700;
        font-size: .7rem;
        margin: 2px;
        display: inline-block;
    }
    .chip-oper {
        background: rgba(56,168,224,.2);
        color: #8cd8ff !important;
        border: 1px solid rgba(56,168,224,.35);
        border-radius: 999px;
        padding: 2px 10px;
        font-weight: 700;
        font-size: .7rem;
        margin: 2px;
        display: inline-block;
    }
    </style>
    """, unsafe_allow_html=True)

    # ── Estructura visual centrada ────────────────────────────────────────
    import base64
    svg_raw = """<svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg">
  <circle cx="50" cy="35" r="22" fill="rgba(30,70,130,0.7)"/>
  <ellipse cx="50" cy="85" rx="35" ry="22" fill="rgba(30,70,130,0.7)"/>
</svg>"""
    svg_b64 = base64.b64encode(svg_raw.encode()).decode()

    st.markdown(f"""
    <div style="text-align:center;margin-bottom:1.8rem;margin-top:3rem">
      <img src="data:image/svg+xml;base64,{svg_b64}"
           width="90" height="90"
           style="display:inline-block;opacity:.85"/>
    </div>
    """, unsafe_allow_html=True)

    if not users_file_exists():
        st.error("No se encontró `usuarios.xlsx`. Contacta al administrador.")
        return

    # Centrar el formulario con columnas
    _, col_form, _ = st.columns([1, 2, 1])
    with col_form:
        with st.form("login_form", clear_on_submit=False):

            st.markdown('<div class="login-label">Username</div>', unsafe_allow_html=True)
            username = st.text_input("u", placeholder="usuario", key="login_user",
                                     label_visibility="collapsed")

            st.markdown('<div class="login-label" style="margin-top:.9rem">Password</div>',
                        unsafe_allow_html=True)
            password = st.text_input("p", type="password", placeholder="••••••••",
                                     key="login_pass", label_visibility="collapsed")

            st.markdown("""
            <div class="login-row">
              <label class="login-remember">
                <input type="checkbox"> Remember me
              </label>
              <span class="login-forgot">Forgot Password?</span>
            </div>
            """, unsafe_allow_html=True)

            submitted = st.form_submit_button("LOGIN", type="primary",
                                              use_container_width=True)

        if submitted:
            if not username.strip() or not password.strip():
                st.error("Completa usuario y contraseña.")
            else:
                ok, msg = login(username, password)
                if ok:
                    st.rerun()
                else:
                    st.error(msg)

        st.markdown("""
        <div class="login-roles">
          <span class="chip-sup">Supervisor</span>
          <span class="chip-oper">Operador</span><br><br>
          ¿Problemas para acceder? Contacta al administrador.
        </div>
        """, unsafe_allow_html=True)
