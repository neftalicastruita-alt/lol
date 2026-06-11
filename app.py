"""
app.py — EASY WAY · Módulo de Etiquetas (con autenticación)
=========================================================
Punto de entrada de la aplicación.
Flujo:
  1. require_auth() — si no hay sesión activa, muestra login y detiene.
  2. render_header() con nombre/rol del usuario y botón de logout.
  3. render_module_switcher() — menú de módulos (el de usuarios solo visible para supervisor).
  4. Renderiza el módulo activo con restricciones de privilegio por rol.
"""

from __future__ import annotations

import html
import io
from pathlib import Path
from datetime import datetime

import pandas as pd
import streamlit as st

from auth import (
    ROLE_SUPERVISOR,
    User,
    logout,
    require_auth,
)
from label_core import (
    DEFAULT_PART,
    build_label,
    guess_column,
    labels_from_dataframe,
    make_qr_data_uri,
    make_zpl,
    read_inventory_file,
    send_to_printer,
    validate_label,
)
from styles import APP_CSS
from usuarios_admin import render_users_panel
from warehouse import render_warehouse_panel
from yardaje import render_yardaje_panel


BASE_DIR   = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"


# ─────────────────────────────────────────────────────────────────────────────
# Configuración de página
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="EASY WAY · Módulo de Etiquetas",
    page_icon=str(ASSETS_DIR / "CREAR ETIQUETA_LOGO.png"),
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(APP_CSS, unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────────────────────
# CSS adicional para elementos de sesión
# ─────────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
.user-chip {
  display: inline-flex; align-items: center; gap: .45rem;
  background: var(--panel-soft); border: 1px solid var(--line);
  border-radius: 999px; padding: .3rem .85rem;
  font-size: .8rem; font-weight: 600; color: var(--ink);
}
.role-sup  { color: var(--green)  !important; }
.role-oper { color: var(--accent) !important; }
.access-denied {
  background: rgba(224,85,85,.12); border: 1px solid rgba(224,85,85,.35);
  border-radius: 4px; padding: 1.1rem 1.3rem; margin: .6rem 0;
  color: #e05555 !important;
}
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────────────────────
# Estado inicial
# ─────────────────────────────────────────────────────────────────────────────
if "label_batch" not in st.session_state:
    st.session_state.label_batch = []
if "active_module" not in st.session_state:
    st.session_state.active_module = "labels"


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de assets
# ─────────────────────────────────────────────────────────────────────────────
def asset_uri(name: str) -> str:
    import base64
    path = ASSETS_DIR / name
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


# ─────────────────────────────────────────────────────────────────────────────
# Header  (muestra usuario y rol + logout)
# ─────────────────────────────────────────────────────────────────────────────
def render_header(user: User) -> None:
    role_label = "Supervisor" if user.is_supervisor else "Operador"
    role_class = "role-sup"  if user.is_supervisor else "role-oper"
    module_copy = {
        "labels": ("Módulo de Etiquetas", "Etiquetas ZPL con QR · Tela, yardas y BIN"),
        "warehouse": ("Módulo de Almacén", "Inventario textil, ubicaciones BIN y conteo cíclico"),
        "yardage": ("Módulo de Yardaje", "Retornos, actualización de stock y etiquetas de reingreso"),
        "users": ("Administración de Usuarios", "Permisos, operadores y supervisores"),
    }
    module_icons = {
        "labels": "CREAR ETIQUETA_LOGO.png",
        "warehouse": "almacen icono.png",
        "yardage": "YARDAJE_LOGO.png",
        "users": "USUARIO_LOGO.png",
    }
    active_module = st.session_state.get("active_module", "labels")
    header_title, header_subtitle = module_copy.get(
        active_module,
        module_copy["labels"],
    )
    header_icon = module_icons.get(active_module, module_icons["labels"])

    st.markdown(
        f"""
        <div class="app-header">
          <img class="header-logo primary-logo"
               src="{asset_uri('logo_empresa.png')}" alt="Logo empresa">
          <img class="active-module-icon"
               src="{asset_uri(header_icon)}" alt="{html.escape(header_title)}">
          <div class="header-copy">
            <h1 class="brand-title">{html.escape(header_title)}</h1>
            <p class="brand-subtitle">{html.escape(header_subtitle)}</p>
          </div>
          <div style="display:flex;align-items:center;gap:.6rem;flex-wrap:wrap">
            <span class="user-chip">
                {html.escape(user.full_name)}
              &nbsp;<span class="{role_class}">- {html.escape(role_label)}</span>
            </span>
          </div>
          <img class="header-logo secondary-logo"
               src="{asset_uri('logo_empresa2.png')}" alt="Logo secundario">
        </div>
        """,
        unsafe_allow_html=True,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Selector de módulos
# ─────────────────────────────────────────────────────────────────────────────
def render_module_switcher(user: User) -> None:
    modules = [
        ("labels",    "Creación de etiquetas", "Activo", "CREAR ETIQUETA_LOGO.png"),
        ("warehouse", "Almacén",               "Activo", "almacen icono.png"),
        ("yardage",   "Yardeo",                "Activo", "YARDAJE_LOGO.png"),
    ]
    # Solo supervisores ven el módulo de usuarios
    if user.is_supervisor:
        modules.append(("users", "Administrar Usuarios", "Solo supervisores", "USUARIO_LOGO.png"))

    with st.sidebar:
        st.image(str(ASSETS_DIR / "logo_empresa2.png"), width=150)
        st.markdown('<div class="module-switch-title">Menú de módulos</div>', unsafe_allow_html=True)

        options = [title for _, title, _, _ in modules]
        ids_by_title = {title: module_id for module_id, title, _, _ in modules}
        status_by_title = {title: status for _, title, status, _ in modules}
        icon_by_title = {title: icon for _, title, _, icon in modules}
        current_title = next(
            (title for module_id, title, _, _ in modules if module_id == st.session_state.active_module),
            options[0],
        )
        selected_title = st.selectbox(
            "Módulo",
            options,
            index=options.index(current_title),
            key="module_panel_select",
        )
        selected_module = ids_by_title[selected_title]
        st.markdown('<div class="sidebar-module-preview">', unsafe_allow_html=True)
        st.image(str(ASSETS_DIR / icon_by_title[selected_title]), width=58)
        st.markdown(
            f"""
            <div class="sidebar-module-title">{html.escape(selected_title)}</div>
            <div class="sidebar-module-status">{html.escape(status_by_title[selected_title])}</div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown("</div>", unsafe_allow_html=True)

        st.divider()
        st.caption(f"Sesión: {user.full_name}")
        if st.button("Cerrar sesión", use_container_width=True, key="btn_logout"):
            logout()
            st.rerun()

    current_title = next(
        (title for module_id, title, _, _ in modules if module_id == st.session_state.active_module),
        options[0],
    )
    if selected_module != st.session_state.active_module:
        st.session_state.active_module = selected_module
        st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# Preview de etiqueta
# ─────────────────────────────────────────────────────────────────────────────
def render_preview(label) -> None:
    qr_src = make_qr_data_uri(label.qr_payload)
    st.markdown(
        f"""
        <div class="preview-label">
          <div>
            <div class="preview-kicker">Número de parte</div>
            <div class="preview-material">{html.escape(label.part_number)}</div>
            <div class="preview-row">
              <div class="preview-label-text">Cantidad disponible</div>
              <div class="preview-value">{html.escape(label.quantity_yards)} YD</div>
            </div>
          </div>
          <div class="qr-panel">
            <img class="qr-image" src="{qr_src}" alt="QR de etiqueta">
            <div class="qr-status">QR</div>
          </div>
          <div class="qr-payload">QR: {html.escape(label.qr_payload)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def add_labels_to_batch(labels) -> None:
    st.session_state.label_batch.extend(labels)


# ─────────────────────────────────────────────────────────────────────────────
# TAB — Crear etiqueta manual (SOLO SUPERVISOR)
# ─────────────────────────────────────────────────────────────────────────────
def manual_tab(user: User) -> None:
    if not user.can("create_manual_label"):
        st.markdown("""
        <div class="access-denied">
           <strong>Acceso restringido.</strong>
          Los operadores no pueden crear etiquetas manuales.
          Usa la pestaña <em>Importar archivo</em> para generar etiquetas desde un Excel o CSV.
        </div>
        """, unsafe_allow_html=True)
        return

    left, right = st.columns([0.9, 1.1], gap="large")

    with left:
        st.subheader("Crear etiqueta")
        st.caption("Captura los datos base. El QR se genera como: Part,Quantity,Fecha.")

        with st.form("manual_label_form", clear_on_submit=False):
            part_number  = st.text_input("Número de parte", value=DEFAULT_PART)
            quantity     = st.number_input("Cantidad en YARDAS", min_value=0.0,
                                           step=0.01, format="%.2f")
            primary, secondary = st.columns([1, 1])
            with primary:
                submit       = st.form_submit_button("Agregar al lote", type="primary",
                                                     use_container_width=True)
            with secondary:
                preview_only = st.form_submit_button("Actualizar vista",
                                                     use_container_width=True)

        label = build_label(part_number, quantity)

        if submit:
            errors = validate_label(label)
            if errors:
                st.error(" ".join(errors))
            else:
                add_labels_to_batch([label])
                st.success(f"Etiqueta agregada: {label.part_number}")

        if preview_only and validate_label(label):
            st.info("Completa número de parte y cantidad para ver la etiqueta.")

    with right:
        st.subheader("Vista previa")
        if validate_label(label):
            st.info("La vista se completará cuando captures número de parte y cantidad.")
        else:
            render_preview(label)
            with st.expander("Ver ZPL generado"):
                st.markdown(
                    f'<div class="zpl-box">{html.escape(make_zpl(label))}</div>',
                    unsafe_allow_html=True,
                )


# ─────────────────────────────────────────────────────────────────────────────
# TAB — Importar archivo (OPERADOR y SUPERVISOR)
# ─────────────────────────────────────────────────────────────────────────────
def import_tab(user: User) -> None:
    if not user.can("import_file"):
        st.markdown('<div class="access-denied"> Sin acceso a esta función.</div>',
                    unsafe_allow_html=True)
        return

    st.subheader("Generar desde archivo")
    st.caption("Acepta CSV o Excel. Para el archivo de tela se usan Part, On Hand y Bin.")

    uploaded_file = st.file_uploader(
        "Subir archivo", type=["csv", "xlsx"], label_visibility="collapsed"
    )

    if uploaded_file is None:
        st.info("Sube un archivo para mapear columnas y convertir filas válidas en etiquetas QR.")
        return

    try:
        df = read_inventory_file(uploaded_file)
    except Exception as exc:
        st.error(f"No se pudo leer el archivo: {exc}")
        return

    if df.empty:
        st.warning("El archivo no contiene filas útiles.")
        return

    st.success(f"{uploaded_file.name} cargado: {len(df):,} filas y {len(df.columns)} columnas.")

    columns = df.columns.tolist()
    c1, c2 = st.columns(2)
    with c1:
        part_column = st.selectbox(
            "Columna número de parte",
            columns,
            index=guess_column(columns, ["Part", "Part Number", "Numero de parte", "Material"]),
        )
    with c2:
        numeric_columns = df.select_dtypes(include="number").columns.tolist()
        qty_guess       = guess_column(columns, ["On Hand", "Quantity", "Qty", "Cantidad", "Yardas"])
        if numeric_columns:
            on_hand_numeric = [col for col in numeric_columns if col.lower().strip() == "on hand"]
            qty_guess       = columns.index(on_hand_numeric[0] if on_hand_numeric else numeric_columns[0])
        quantity_column = st.selectbox("Columna cantidad en YARDAS", columns, index=qty_guess)

    labels = labels_from_dataframe(
        df=df,
        part_column=part_column,
        quantity_column=quantity_column,
    )

    m1, m2, m3 = st.columns(3)
    m1.metric("Filas leídas",      f"{len(df):,}")
    m2.metric("Etiquetas válidas", f"{len(labels):,}")
    m3.metric("Omitidas",          f"{len(df) - len(labels):,}")

    with st.expander("Vista previa de archivo", expanded=True):
        st.dataframe(df.head(25), use_container_width=True, hide_index=True)

    col_add, col_download = st.columns([1, 1])
    with col_add:
        if st.button(
            "Agregar etiquetas válidas al lote",
            type="primary", use_container_width=True, disabled=not labels
        ):
            add_labels_to_batch(labels)
            st.success(f"{len(labels):,} etiqueta(s) agregada(s) al lote.")
    with col_download:
        if labels:
            zpl = "\n".join(make_zpl(label) for label in labels)
            st.download_button(
                "Descargar ZPL de este archivo",
                data=zpl.encode("utf-8"),
                file_name=f"etiquetas_archivo_{datetime.now().strftime('%Y%m%d_%H%M')}.zpl",
                mime="text/plain",
                use_container_width=True,
            )


# ─────────────────────────────────────────────────────────────────────────────
# TAB — Lote e impresión (OPERADOR y SUPERVISOR, borrar solo SUPERVISOR)
# ─────────────────────────────────────────────────────────────────────────────
def batch_tab(user: User) -> None:
    if not user.can("view_batch"):
        st.markdown('<div class="access-denied"> Sin acceso a esta función.</div>',
                    unsafe_allow_html=True)
        return

    labels = st.session_state.label_batch
    st.subheader("Lote de etiquetas")

    if not labels:
        st.info("Todavía no hay etiquetas en el lote. Crea una manual o importa un archivo.")
        return

    df_batch = pd.DataFrame([
        {
            "Part":             label.part_number,
            "On Hand (YARDAS)": label.quantity_yards,
            "QR":               label.qr_payload,
        }
        for label in labels
    ])

    top1, top2 = st.columns(2)
    top1.metric("Etiquetas en lote", len(labels))
    top2.metric("Primer Part",       labels[0].part_number)

    selected = st.number_input(
        "Etiqueta a revisar", min_value=1, max_value=len(labels), value=1, step=1
    )
    label = labels[int(selected) - 1]

    left, right = st.columns([1, 1], gap="large")
    with left:
        render_preview(label)
    with right:
        st.dataframe(df_batch, use_container_width=True, hide_index=True, height=330)

    copies  = st.number_input("Copias por etiqueta", min_value=1, max_value=99, value=1, step=1)
    all_zpl = "\n".join(make_zpl(item, copies=copies) for item in labels)

    st.divider()

    # Acciones del lote
    btn_cols = st.columns([1, 1, 1, 1])

    with btn_cols[0]:
        st.download_button(
            "Descargar lote ZPL",
            data=all_zpl.encode("utf-8"),
            file_name=f"lote_{datetime.now().strftime('%Y%m%d_%H%M')}.zpl",
            mime="text/plain",
            use_container_width=True,
        )
    with btn_cols[1]:
        csv_buf = io.StringIO()
        df_batch.to_csv(csv_buf, index=False)
        st.download_button(
            "Exportar lote CSV",
            data=csv_buf.getvalue().encode("utf-8"),
            file_name=f"lote_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with btn_cols[2]:
        # Borrar etiqueta individual del lote — solo supervisor
        if user.can("delete_from_batch"):
            if st.button("Borrar seleccionada", use_container_width=True):
                idx = int(selected) - 1
                st.session_state.label_batch.pop(idx)
                st.success(f"Etiqueta {idx + 1} eliminada del lote.")
                st.rerun()
        else:
            st.button("Borrar seleccionada", use_container_width=True, disabled=True,
                      help="Solo supervisores pueden eliminar etiquetas del lote.")

    with btn_cols[3]:
        # Limpiar lote completo — solo supervisor
        if user.can("clear_batch"):
            if st.button("Limpiar lote", use_container_width=True):
                st.session_state.label_batch = []
                st.rerun()
        else:
            st.button("Limpiar lote", use_container_width=True, disabled=True,
                      help="Solo supervisores pueden limpiar el lote.")

    # Impresora de red
    with st.expander("Impresora de red", expanded=False):
        st.markdown(
            f"""
            <div class="print-strip">
              <img src="{asset_uri('imprimir icono.png')}" alt="Impresión">
              <div>
                <strong>Salida a impresora industrial</strong>
                <span>Revisa el QR visible antes de enviar el lote.</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        p1, p2, p3 = st.columns([1, 0.5, 1])
        with p1:
            printer_ip   = st.text_input("IP impresora", value="192.168.1.100")
        with p2:
            printer_port = st.number_input("Puerto", min_value=1, max_value=65535, value=9100, step=1)
        with p3:
            st.write("")
            st.write("")
            if user.can("print_labels"):
                if st.button("Enviar lote a impresora", type="primary", use_container_width=True):
                    try:
                        send_to_printer(all_zpl, printer_ip, printer_port)
                        st.success(f"Lote enviado a {printer_ip}:{printer_port}.")
                    except Exception as exc:
                        st.error(f"No se pudo imprimir: {exc}")
            else:
                st.button("Enviar lote a impresora", use_container_width=True, disabled=True)

    with st.expander("ZPL de la etiqueta seleccionada"):
        st.markdown(
            f'<div class="zpl-box">{html.escape(make_zpl(label, copies=copies))}</div>',
            unsafe_allow_html=True,
        )


# ─────────────────────────────────────────────────────────────────────────────
# PUNTO DE ENTRADA
# ─────────────────────────────────────────────────────────────────────────────

# 1. Validar sesión — si no hay sesión, muestra login y detiene
user: User = require_auth()

# 2. Menú lateral izquierdo
render_module_switcher(user)

# 3. Header con datos del usuario
render_header(user)

# 4. Contenido principal
module = st.session_state.active_module

if module == "labels":
    tab_manual_ui, tab_import_ui, tab_batch_ui = st.tabs([
        "  Crear etiqueta",
        "  Importar archivo",
        "  Lote e impresión",
    ])
    with tab_manual_ui:
        manual_tab(user)
    with tab_import_ui:
        import_tab(user)
    with tab_batch_ui:
        batch_tab(user)

elif module == "warehouse":
    render_warehouse_panel(user)

elif module == "yardage":
    render_yardaje_panel(user)

elif module == "users":
    # Doble verificación: solo supervisor puede llegar aquí
    if not user.is_supervisor:
        st.markdown(
            '<div class="access-denied"> Este módulo es exclusivo para supervisores.</div>',
            unsafe_allow_html=True,
        )
    else:
        render_users_panel(user)
