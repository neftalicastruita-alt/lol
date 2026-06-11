"""
usuarios_admin.py — EASY WAY · Panel de Administración de Usuarios
===============================================================
Solo accesible para rol 'supervisor'.
Permite: ver, crear, cambiar contraseña, activar/desactivar y eliminar usuarios.

Distribución rediseñada:
  - Header con imagen USUARIO_LOGO + métricas en 2x2
  - Layout de dos columnas: lista izquierda | formulario creación derecha (siempre visible)
  - Acciones por fila compactas con formulario de contraseña inline
"""

from __future__ import annotations

import base64
import html
from pathlib import Path

import streamlit as st

from auth import (
    ROLE_OPERADOR,
    ROLE_SUPERVISOR,
    User,
    add_user,
    change_password,
    delete_user,
    get_all_users,
    toggle_user_active,
)

ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def _asset_b64(name: str) -> str:
    p = ASSETS_DIR / name
    return base64.b64encode(p.read_bytes()).decode() if p.exists() else ""


def _role_badge(role: str) -> str:
    if role == ROLE_SUPERVISOR:
        return (
            '<span style="background:rgba(46,194,126,.18);color:#2ec27e;'
            'border:1px solid rgba(46,194,126,.35);border-radius:999px;'
            'padding:2px 10px;font-size:.7rem;font-weight:700">Supervisor</span>'
        )
    return (
        '<span style="background:rgba(56,168,224,.18);color:#38a8e0;'
        'border:1px solid rgba(56,168,224,.35);border-radius:999px;'
        'padding:2px 10px;font-size:.7rem;font-weight:700">Operador</span>'
    )


def _status_dot(active) -> str:
    on = str(active).lower() in ("true", "1", "sí", "si", "yes")
    if on:
        return '<span style="color:#2ec27e;font-size:.75rem;font-weight:700">● Activo</span>'
    return '<span style="color:#e05555;font-size:.75rem;font-weight:700">○ Inactivo</span>'


def _is_active(val) -> bool:
    return str(val).lower() in ("true", "1", "sí", "si", "yes")


# ─────────────────────────────────────────────────────────────────────────────
# Sección: Header del módulo
# ─────────────────────────────────────────────────────────────────────────────
def _render_module_header(df) -> None:
    logo_b64 = _asset_b64("USUARIO_LOGO.png")
    logo_html = (
        f'<img src="data:image/png;base64,{logo_b64}" '
        f'style="width:64px;height:64px;object-fit:contain;'
        f'background:linear-gradient(135deg,#1a2a4a,#2a3a6a);'
        f'border:1px solid rgba(255,255,255,.1);border-radius:4px;padding:.4rem">'
        if logo_b64 else '<div style="font-size:2.5rem">👥</div>'
    )

    total   = len(df)
    sups    = int((df["rol"] == ROLE_SUPERVISOR).sum())
    opers   = int((df["rol"] == ROLE_OPERADOR).sum())
    activos = int(df["activo"].apply(_is_active).sum())

    st.markdown(f"""
    <div style="background:var(--panel);border:1px solid var(--line);border-radius:4px;
                padding:1.1rem 1.4rem;margin-bottom:1.2rem;
                display:flex;align-items:center;gap:1.2rem">
      {logo_html}
      <div style="flex:1">
        <div style="font-weight:800;font-size:1.1rem;color:var(--ink);
                    margin-bottom:.18rem">Administración de Usuarios</div>
        <div style="font-size:.8rem;color:var(--muted)">
          Gestiona cuentas, roles y contraseñas · Solo supervisores
        </div>
      </div>
      <!-- métricas inline 2x2 -->
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:.5rem .9rem;text-align:center">
        <div style="background:var(--panel-soft);border:1px solid var(--line);
                    border-radius:4px;padding:.45rem .8rem">
          <div style="font-size:1.25rem;font-weight:800;color:var(--ink);
                      font-family:'JetBrains Mono',monospace">{total}</div>
          <div style="font-size:.62rem;color:var(--muted);text-transform:uppercase;
                      letter-spacing:.08em">Total</div>
        </div>
        <div style="background:var(--panel-soft);border:1px solid var(--line);
                    border-radius:4px;padding:.45rem .8rem">
          <div style="font-size:1.25rem;font-weight:800;color:#2ec27e;
                      font-family:'JetBrains Mono',monospace">{activos}</div>
          <div style="font-size:.62rem;color:var(--muted);text-transform:uppercase;
                      letter-spacing:.08em">Activos</div>
        </div>
        <div style="background:var(--panel-soft);border:1px solid var(--line);
                    border-radius:4px;padding:.45rem .8rem">
          <div style="font-size:1.25rem;font-weight:800;color:#2ec27e;
                      font-family:'JetBrains Mono',monospace">{sups}</div>
          <div style="font-size:.62rem;color:var(--muted);text-transform:uppercase;
                      letter-spacing:.08em">Supervisores</div>
        </div>
        <div style="background:var(--panel-soft);border:1px solid var(--line);
                    border-radius:4px;padding:.45rem .8rem">
          <div style="font-size:1.25rem;font-weight:800;color:#38a8e0;
                      font-family:'JetBrains Mono',monospace">{opers}</div>
          <div style="font-size:.62rem;color:var(--muted);text-transform:uppercase;
                      letter-spacing:.08em">Operadores</div>
        </div>
      </div>
    </div>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# Sección: Lista de usuarios (columna izquierda)
# ─────────────────────────────────────────────────────────────────────────────
def _render_user_list(df, current_user: User) -> None:
    st.markdown(
        '<div style="font-size:.72rem;font-weight:700;color:var(--muted);'
        'text-transform:uppercase;letter-spacing:.1em;margin-bottom:.6rem">'
        'Usuarios registrados</div>',
        unsafe_allow_html=True,
    )

    for _, row in df.iterrows():
        uname   = str(row.get("usuario",         "—"))
        role    = str(row.get("rol",             "—"))
        nombre  = str(row.get("nombre_completo", "—"))
        activo  = row.get("activo", False)
        creado  = str(row.get("creado_por",      "—"))
        fecha   = str(row.get("fecha_creacion",  "—"))
        is_self = uname.lower() == current_user.username.lower()
        active_bool = _is_active(activo)

        you_tag = (
            '<span style="font-size:.68rem;color:var(--accent);font-weight:700">(tú)</span>'
            if is_self else ""
        )

        # Tarjeta de usuario
        st.markdown(f"""
        <div style="background:var(--panel-soft);border:1px solid var(--line);
                    border-left:3px solid {'#2ec27e' if role == ROLE_SUPERVISOR else '#38a8e0'};
                    border-radius:4px;padding:.75rem .9rem;margin-bottom:.35rem">
          <div style="display:flex;align-items:center;gap:.5rem;flex-wrap:wrap;margin-bottom:.25rem">
            <span style="font-weight:800;font-size:.92rem;color:var(--ink)">{html.escape(uname)}</span>
            {_role_badge(role)}
            {_status_dot(activo)}
            {you_tag}
          </div>
          <div style="font-size:.78rem;color:var(--muted)">
            {html.escape(nombre)}
            <span style="margin:0 .4rem;opacity:.4">·</span>
            Creado por <strong style="color:var(--ink)">{html.escape(creado)}</strong>
            <span style="margin:0 .4rem;opacity:.4">·</span>
            {html.escape(fecha)}
          </div>
        </div>
        """, unsafe_allow_html=True)

        # Acciones en una fila compacta
        a1, a2, a3 = st.columns([1, 1, 1])
        with a1:
            lbl = "Desactivar" if active_bool else "Activar"
            if st.button(lbl, key=f"tog_{uname}", use_container_width=True,
                         disabled=is_self):
                ok, msg = toggle_user_active(uname, not active_bool)
                st.success(msg) if ok else st.error(msg)
                st.rerun()
        with a2:
            if st.button("Contraseña", key=f"pwd_{uname}", use_container_width=True):
                # Toggle el formulario inline
                flag = f"_pwd_open_{uname}"
                st.session_state[flag] = not st.session_state.get(flag, False)
                st.rerun()
        with a3:
            if st.button("Eliminar", key=f"del_{uname}", use_container_width=True,
                         disabled=is_self):
                ok, msg = delete_user(uname, current_user.username)
                st.success(msg) if ok else st.error(msg)
                st.rerun()

        # Formulario contraseña inline — solo visible cuando está abierto
        if st.session_state.get(f"_pwd_open_{uname}", False):
            with st.form(f"_form_pwd_{uname}", clear_on_submit=True):
                new_pwd = st.text_input(
                    f"Nueva contraseña para {uname}",
                    type="password", placeholder="Mínimo 8 caracteres",
                )
                sc, cc = st.columns(2)
                with sc:
                    save   = st.form_submit_button("Guardar",  type="primary", use_container_width=True)
                with cc:
                    cancel = st.form_submit_button("Cancelar", use_container_width=True)

            if save:
                if len(new_pwd) < 8:
                    st.error("Mínimo 8 caracteres.")
                else:
                    ok, msg = change_password(uname, new_pwd)
                    st.success(msg) if ok else st.error(msg)
                    st.session_state[f"_pwd_open_{uname}"] = False
                    st.rerun()
            if cancel:
                st.session_state[f"_pwd_open_{uname}"] = False
                st.rerun()

        # Separador sutil entre usuarios
        st.markdown(
            '<div style="height:1px;background:var(--line);margin:.1rem 0 .5rem"></div>',
            unsafe_allow_html=True,
        )


# ─────────────────────────────────────────────────────────────────────────────
# Sección: Formulario crear usuario (columna derecha, siempre visible)
# ─────────────────────────────────────────────────────────────────────────────
def _render_create_form(current_user: User) -> None:
    st.markdown("""
    <div style="background:var(--panel);border:1px solid var(--line);
                border-top:3px solid var(--green);border-radius:4px;
                padding:1rem 1.1rem;margin-bottom:1rem">
      <div style="font-size:.72rem;font-weight:700;color:var(--muted);
                  text-transform:uppercase;letter-spacing:.1em;margin-bottom:.6rem">
        Crear nuevo usuario
      </div>
    """, unsafe_allow_html=True)

    with st.form("form_new_user", clear_on_submit=True):
        new_username = st.text_input("Usuario *",         placeholder="ej: mlopez")
        new_fullname = st.text_input("Nombre completo *", placeholder="ej: María López")
        new_role     = st.selectbox(
            "Rol *",
            [ROLE_OPERADOR, ROLE_SUPERVISOR],
            format_func=lambda r: "Operador" if r == ROLE_OPERADOR else "Supervisor",
        )
        new_password = st.text_input(
            "Contraseña *", type="password", placeholder="Mínimo 8 caracteres"
        )

        # Indicador visual de rol seleccionado
        role_color = "#2ec27e" if new_role == ROLE_SUPERVISOR else "#38a8e0"
        role_label = "Supervisor — todos los privilegios" if new_role == ROLE_SUPERVISOR \
                     else "Operador — importar y consultar"
        st.markdown(
            f'<div style="font-size:.75rem;color:{role_color};'
            f'margin:.2rem 0 .6rem;font-weight:600">↳ {role_label}</div>',
            unsafe_allow_html=True,
        )

        submit_new = st.form_submit_button(
            "Crear usuario", type="primary", use_container_width=True
        )

    st.markdown("</div>", unsafe_allow_html=True)

    if submit_new:
        errors = []
        if not new_username.strip(): errors.append("Usuario requerido.")
        if not new_fullname.strip(): errors.append("Nombre completo requerido.")
        if len(new_password) < 8:    errors.append("Contraseña mínimo 8 caracteres.")

        if errors:
            st.error(" · ".join(errors))
        else:
            ok, msg = add_user(
                username=new_username,
                password=new_password,
                role=new_role,
                full_name=new_fullname,
                created_by=current_user.username,
            )
            st.success(msg) if ok else st.error(msg)
            if ok:
                st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# Punto de entrada principal
# ─────────────────────────────────────────────────────────────────────────────
def render_users_panel(current_user: User) -> None:
    df = get_all_users()
    if df is None:
        st.error("No se pudo leer el archivo de usuarios.")
        return

    # Header con logo + métricas 2x2
    _render_module_header(df)

    # Dos columnas: lista (izq) | crear nuevo (der)
    col_list, col_form = st.columns([1.6, 1], gap="large")

    with col_list:
        _render_user_list(df, current_user)

    with col_form:
        _render_create_form(current_user)
