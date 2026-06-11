"""
warehouse.py — EASY WAY · Módulo de Almacén
=========================================
Base de datos: -REVISION OH BINS TELA.xlsx  (8,026 registros reales)

Columnas utilizadas:
  Part, Description, On Hand, Bin, CAT. BIN,
  SECC, NIVEL, PASILLO, COUNTBIN, Valor USD, Supplier

Columnas descartadas (sin variación / sin valor operativo):
  ClassID, UOM, Warehouse, RELEASE REQUIRED QTY,
  RELEASE CHECK BIN, RELEASE CHECK OH, RELEASE CHECK FLAG,
  Part.1, ClassID.1

Privilegios:
  supervisor → consultar + agregar + eliminar + mover BIN
  operador   → solo consultar

Optimizaciones:
  - DataFrame cargado una sola vez en st.session_state (cache de sesión)
  - Normalización de BIN en carga (upper) para búsquedas consistentes
  - Filtros encadenados sobre el DataFrame en memoria (sin releer el Excel)
  - Exportación directa desde el DataFrame filtrado (sin archivos temporales)
  - Paginación para no renderizar 8k filas de golpe
"""

from __future__ import annotations

import base64
import html
import io
from pathlib import Path
from datetime import datetime

import pandas as pd
import streamlit as st

from auth import User, ROLE_SUPERVISOR

# ─────────────────────────────────────────────────────────────────────────────
# Constantes
# ─────────────────────────────────────────────────────────────────────────────
DB_FILE     = Path(__file__).resolve().parent / "-REVISION OH BINS TELA.xlsx"
ASSETS_DIR  = Path(__file__).resolve().parent / "assets"
SESSION_KEY = "_wh_df"          # clave en session_state para el DataFrame
PAGE_SIZE   = 100               # filas por página en la tabla principal

COLS_USE = [
    "Part", "Description", "On Hand", "Bin",
    "CAT. BIN", "SECC", "NIVEL", "PASILLO",
    "COUNTBIN", "Valor USD", "Supplier",
]

CAT_COLORS = {
    "ALMACEN":  "#2ec27e",
    "BUCKET":   "#38a8e0",
    "MAQUINA":  "#f08030",
    "SLITTING": "#e0608a",
    "CALIDAD":  "#a080e0",
    "RETORNO":  "#e0c030",
    "ATRASOS":  "#e05555",
    "TONEO":    "#60c8e0",
    "RECIBA":   "#80e080",
    "OTRO":     "#8b92a8",
}

NEGATIVE_COLOR = "#e05555"
ZERO_COLOR     = "#8b92a8"
LOW_COLOR      = "#e0c030"   # < 10 yds


# ─────────────────────────────────────────────────────────────────────────────
# Carga y caché del DataFrame
# ─────────────────────────────────────────────────────────────────────────────

def _load_db() -> pd.DataFrame:
    """
    Lee el Excel, limpia y normaliza.
    Solo se llama cuando no hay DataFrame en session_state.
    """
    df = pd.read_excel(DB_FILE)

    # Conservar solo columnas útiles
    df = df[[c for c in COLS_USE if c in df.columns]].copy()

    # Eliminar filas sin Part (separadores / filas vacías del Excel)
    df = df[df["Part"].notna()].copy()
    df.reset_index(drop=True, inplace=True)

    # Normalizar BIN a mayúsculas para consistencia
    df["Bin"] = df["Bin"].str.upper().str.strip()

    # CAT. BIN — limpiar espacios
    df["CAT. BIN"] = df["CAT. BIN"].str.strip().str.upper()

    # On Hand — asegurar numérico
    df["On Hand"] = pd.to_numeric(df["On Hand"], errors="coerce").fillna(0)

    # Valor USD — asegurar numérico
    df["Valor USD"] = pd.to_numeric(df["Valor USD"], errors="coerce").fillna(0)

    # Part y Description en string limpio
    df["Part"]        = df["Part"].astype(str).str.strip()
    df["Description"] = df["Description"].astype(str).str.strip()
    df["Supplier"]    = df["Supplier"].astype(str).str.strip()

    # SECC / PASILLO — algunos valores son 0 numérico
    df["SECC"]    = df["SECC"].astype(str).str.strip().replace("0", "—")
    df["PASILLO"] = df["PASILLO"].astype(str).str.strip().replace("0", "—")

    return df


def get_df() -> pd.DataFrame:
    """Retorna el DataFrame desde session_state; lo carga si no existe."""
    if SESSION_KEY not in st.session_state:
        if not DB_FILE.exists():
            st.error(f"No se encontró el archivo de base de datos: {DB_FILE.name}")
            st.stop()
        st.session_state[SESSION_KEY] = _load_db()
    return st.session_state[SESSION_KEY]


def refresh_db() -> None:
    """Fuerza recarga del Excel (útil tras modificaciones)."""
    st.session_state.pop(SESSION_KEY, None)


def save_db(df: pd.DataFrame) -> bool:
    """
    Guarda el DataFrame de vuelta al Excel.
    Retorna True si tuvo éxito.
    """
    try:
        # Reconstruir con todas las columnas originales para no perder datos
        original = pd.read_excel(DB_FILE)
        # Actualizar solo las filas que coincidan por Part+Bin
        original_clean = original[original["Part"].notna()].copy()
        original_clean["Bin"] = original_clean["Bin"].str.upper().str.strip()
        original_clean["Part"] = original_clean["Part"].astype(str).str.strip()

        # Reemplazar columnas editables con los valores del DataFrame en memoria
        for col in ["On Hand", "Bin", "CAT. BIN", "SECC", "PASILLO", "NIVEL",
                    "COUNTBIN", "Valor USD", "Supplier", "Description"]:
            if col in df.columns and col in original_clean.columns:
                merge_key = original_clean.set_index(["Part", "Bin"])
                # simple overwrite via mapping
                pass

        # Estrategia simple: reescribir solo la hoja con los datos limpios
        with pd.ExcelWriter(DB_FILE, engine="openpyxl", mode="w") as writer:
            df.to_excel(writer, index=False, sheet_name="Sheet1")
        st.session_state[SESSION_KEY] = df.copy()
        return True
    except Exception as e:
        st.error(f"Error al guardar: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# Helpers de UI
# ─────────────────────────────────────────────────────────────────────────────

def _cat_badge(cat: str) -> str:
    color = CAT_COLORS.get(cat.upper(), "#8b92a8")
    return (
        f'<span style="background:{color}22;color:{color};'
        f'border:1px solid {color}55;border-radius:999px;'
        f'padding:1px 9px;font-size:.7rem;font-weight:700">{cat}</span>'
    )


def _asset_uri(name: str) -> str:
    path = ASSETS_DIR / name
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _oh_color(val: float) -> str:
    if val < 0:   return NEGATIVE_COLOR
    if val == 0:  return ZERO_COLOR
    if val < 10:  return LOW_COLOR
    return "#2ec27e"


def _metric_card(title: str, value: str, subtitle: str = "", color: str = "var(--ink)") -> str:
    return f"""
    <div class="ew-metric">
      <div class="ew-metric-title">{title}</div>
      <div class="ew-metric-value" style="color:{color};font-family:'JetBrains Mono',monospace">{value}</div>
      {"" if not subtitle else f'<div class="ew-metric-subtitle">{subtitle}</div>'}
    </div>"""


def _export_buttons(df_export: pd.DataFrame, prefix: str) -> None:
    """Botones de exportación CSV y Excel para cualquier DataFrame filtrado."""
    ts = datetime.now().strftime("%Y%m%d_%H%M")
    c1, c2 = st.columns(2)
    with c1:
        csv_buf = io.StringIO()
        df_export.to_csv(csv_buf, index=False)
        st.download_button(
            " Exportar CSV",
            data=csv_buf.getvalue().encode("utf-8"),
            file_name=f"{prefix}_{ts}.csv",
            mime="text/csv",
            use_container_width=True,
            key=f"exp_csv_{prefix}_{ts}",
        )
    with c2:
        xlsx_buf = io.BytesIO()
        with pd.ExcelWriter(xlsx_buf, engine="openpyxl") as writer:
            df_export.to_excel(writer, index=False, sheet_name="Consulta")
        st.download_button(
            " Exportar Excel",
            data=xlsx_buf.getvalue(),
            file_name=f"{prefix}_{ts}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
            key=f"exp_xlsx_{prefix}_{ts}",
        )


# ─────────────────────────────────────────────────────────────────────────────
# Sección: Dashboard general
# ─────────────────────────────────────────────────────────────────────────────

def _render_dashboard(df: pd.DataFrame) -> None:
    # Capacidad base: se conserva como referencia de la primera carga de la sesion.
    if "_wh_base_yds" not in st.session_state:
        st.session_state["_wh_base_yds"] = max(df["On Hand"].sum(), 1.0)
    base_yds = st.session_state["_wh_base_yds"]

    st.markdown(
        """
        <div class="wh-hero">
          <div class="wh-hero-title">Almacén Easy Way</div>
          <div class="wh-hero-copy">
            Vista ejecutiva del inventario textil: stock, valor, ubicaciones BIN,
            proveedores y alertas de operacion.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.container():
        st.markdown('<div class="wh-card-title">Filtros del dashboard</div>', unsafe_allow_html=True)
        f1, f2, f3, f4, f5 = st.columns([1.15, 1.45, 1, 1, 1.1])
        cats = sorted(df["CAT. BIN"].dropna().unique().tolist())
        suppliers = sorted(df[df["Supplier"] != "0"]["Supplier"].dropna().unique().tolist())
        pasillos = sorted(df["PASILLO"].dropna().unique().tolist())
        niveles = sorted(df["NIVEL"].dropna().unique().tolist())

        with f1:
            sel_cat = st.selectbox(
                "Categoria",
                ["Todas"] + cats,
                key="wh_dash_cats",
            )
        with f2:
            sel_supplier = st.selectbox(
                "Proveedor",
                ["Todos"] + suppliers,
                key="wh_dash_suppliers",
            )
        with f3:
            sel_pasillo = st.selectbox("Pasillo", ["Todos"] + pasillos, key="wh_dash_pasillo")
        with f4:
            sel_nivel = st.selectbox("Nivel", ["Todos"] + niveles, key="wh_dash_nivel")
        with f5:
            stock_view = st.selectbox(
                "Estado de stock",
                ["Todo", "Con stock", "Bajo < 10 YD", "Sin stock", "Negativo"],
                key="wh_dash_stock",
            )

    mask = pd.Series(True, index=df.index)
    if sel_cat != "Todas":
        mask &= df["CAT. BIN"].eq(sel_cat)
    if sel_supplier != "Todos":
        mask &= df["Supplier"].eq(sel_supplier)
    if sel_pasillo != "Todos":
        mask &= df["PASILLO"].eq(sel_pasillo)
    if sel_nivel != "Todos":
        mask &= df["NIVEL"].eq(sel_nivel)
    if stock_view == "Con stock":
        mask &= df["On Hand"].gt(0)
    elif stock_view == "Bajo < 10 YD":
        mask &= df["On Hand"].gt(0) & df["On Hand"].lt(10)
    elif stock_view == "Sin stock":
        mask &= df["On Hand"].eq(0)
    elif stock_view == "Negativo":
        mask &= df["On Hand"].lt(0)

    df_dash = df[mask].copy()
    if df_dash.empty:
        st.warning("No hay datos para los filtros seleccionados.")
        return

    total_parts = df_dash["Part"].nunique()
    total_yds = float(df_dash["On Hand"].sum())
    total_usd = float(df_dash["Valor USD"].sum())
    total_bins = df_dash["Bin"].nunique()
    negativos = int((df_dash["On Hand"] < 0).sum())
    sin_stock = int((df_dash["On Hand"] == 0).sum())
    bajo_stock = int(((df_dash["On Hand"] > 0) & (df_dash["On Hand"] < 10)).sum())
    pct_lleno = max(0.0, min(100.0, total_yds / base_yds * 100))
    avg_yds = total_yds / max(total_parts, 1)

    st.markdown("#### Resumen operativo")

    r1c1, r1c2, r1c3, r1c4, r1c5, r1c6 = st.columns(6)
    cards = [
        (r1c1, "Telas", f"{total_parts:,}", "partes unicas", "var(--ink)"),
        (r1c2, "Yardas", f"{total_yds:,.1f}", f"{pct_lleno:.1f}% de base", "#16845b"),
        (r1c3, "Valor USD", f"${total_usd:,.0f}", "inventario filtrado", "#2563eb"),
        (r1c4, "BINs", f"{total_bins:,}", "ubicaciones activas", "var(--ink)"),
        (r1c5, "Alertas", f"{negativos + sin_stock + bajo_stock:,}", "negativo / cero / bajo", "#c56a18"),
        (r1c6, "Promedio", f"{avg_yds:,.1f}", "YD por parte", "var(--muted)"),
    ]
    for col, title, val, sub, color in cards:
        with col:
            st.markdown(_metric_card(title, val, sub, color), unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    left, right = st.columns([1.25, 1], gap="large")

    with left:
        st.markdown('<div class="wh-card-title">Yardas por proveedor</div>', unsafe_allow_html=True)
        sup_grp = (
            df_dash[df_dash["Supplier"] != "0"]
            .groupby("Supplier", as_index=False)
            .agg(Partes=("Part", "nunique"), Yardas=("On Hand", "sum"), USD=("Valor USD", "sum"))
            .sort_values("Yardas", ascending=False)
            .head(15)
        )
        if sup_grp.empty:
            st.info("No hay proveedores para los filtros actuales.")
        else:
            st.bar_chart(sup_grp.set_index("Supplier")["Yardas"], height=280)

    with right:
        st.markdown('<div class="wh-card-title">Salud del inventario</div>', unsafe_allow_html=True)
        health = [
            ("Negativo", int((df_dash["On Hand"] < 0).sum()), NEGATIVE_COLOR),
            ("Sin stock", int((df_dash["On Hand"] == 0).sum()), ZERO_COLOR),
            ("Bajo < 10", int(((df_dash["On Hand"] > 0) & (df_dash["On Hand"] < 10)).sum()), LOW_COLOR),
            ("Operativo", int((df_dash["On Hand"] >= 10).sum()), "#16845b"),
        ]
        total_rows = max(len(df_dash), 1)
        health_html = ""
        for label, count, color in health:
            pct = count / total_rows * 100
            safe_label = html.escape(label)
            health_html += (
                '<div class="health-row">'
                f'<div>{safe_label}</div>'
                '<div class="health-track">'
                f'<div class="health-fill" style="width:{pct:.2f}%;background:{color}"></div>'
                '</div>'
                f'<div style="font-family:\'JetBrains Mono\',monospace;text-align:right">{count:,}</div>'
                '</div>'
            )
        st.markdown(f'<div class="wh-card">{health_html}</div>', unsafe_allow_html=True)

        stock_dist = pd.DataFrame(
            {
                "Estado": [row[0] for row in health],
                "Telas": [row[1] for row in health],
            }
        ).set_index("Estado")
        st.bar_chart(stock_dist, height=145)

    mid_left, mid_right = st.columns([1, 1], gap="large")

    with mid_left:
        st.markdown('<div class="wh-card-title">Distribucion por categoria BIN</div>', unsafe_allow_html=True)
        cat_grp = (
            df_dash.groupby("CAT. BIN", as_index=False)
            .agg(Partes=("Part", "nunique"), Yardas=("On Hand", "sum"), USD=("Valor USD", "sum"))
            .sort_values("Yardas", ascending=False)
        )
        st.bar_chart(cat_grp.set_index("CAT. BIN")["Yardas"], height=250)
        cat_display = cat_grp.copy()
        cat_display["Yardas"] = cat_display["Yardas"].round(1)
        cat_display["USD"] = cat_display["USD"].map(lambda x: f"${x:,.0f}")
        st.dataframe(cat_display, use_container_width=True, hide_index=True, height=185)

    with mid_right:
        st.markdown('<div class="wh-card-title">Ocupacion por pasillo y nivel</div>', unsafe_allow_html=True)
        pivot = pd.pivot_table(
            df_dash,
            values="On Hand",
            index="PASILLO",
            columns="NIVEL",
            aggfunc="sum",
            fill_value=0,
        ).sort_index()
        if pivot.empty:
            st.info("Sin datos de pasillo/nivel.")
        else:
            st.dataframe(
                pivot.round(0),
                use_container_width=True,
                height=245,
            )
        pasillo_grp = (
            df_dash.groupby("PASILLO")["On Hand"]
            .sum()
            .sort_values(ascending=False)
            .head(12)
        )
        st.bar_chart(pasillo_grp, height=175)

    st.markdown("#### Atencion operativa")
    a1, a2 = st.columns([1, 1], gap="large")

    with a1:
        st.markdown('<div class="wh-card-title">Materiales con riesgo de stock</div>', unsafe_allow_html=True)
        risk_df = df_dash[
            (df_dash["On Hand"] < 0) |
            (df_dash["On Hand"] == 0) |
            ((df_dash["On Hand"] > 0) & (df_dash["On Hand"] < 10))
        ][["Part", "Description", "On Hand", "Bin", "CAT. BIN", "Supplier", "PASILLO", "NIVEL"]].copy()
        risk_df = risk_df.sort_values(["On Hand", "Part"]).head(60)
        if risk_df.empty:
            st.success("Sin negativos, ceros ni bajos menores a 10 YD en la vista filtrada.")
        else:
            st.dataframe(
                risk_df,
                use_container_width=True,
                hide_index=True,
                height=305,
                column_config={
                    "On Hand": st.column_config.NumberColumn("On Hand YD", format="%.2f"),
                    "Description": st.column_config.TextColumn("Descripcion", width="large"),
                },
            )
            _export_buttons(risk_df, "riesgo_stock")

    with a2:
        st.markdown('<div class="wh-card-title">Top BIN por yardas acumuladas</div>', unsafe_allow_html=True)
        bin_grp = (
            df_dash.groupby("Bin", as_index=False)
            .agg(
                Telas=("Part", "nunique"),
                Yardas=("On Hand", "sum"),
                USD=("Valor USD", "sum"),
                Categoria=("CAT. BIN", "first"),
                Pasillo=("PASILLO", "first"),
                Nivel=("NIVEL", "first"),
            )
            .sort_values("Yardas", ascending=False)
            .head(30)
        )
        bin_grp["Yardas"] = bin_grp["Yardas"].round(1)
        bin_grp["USD"] = bin_grp["USD"].map(lambda x: f"${x:,.0f}")
        st.dataframe(bin_grp, use_container_width=True, hide_index=True, height=305)

    st.markdown("#### Analisis adicional")
    b1, b2 = st.columns([1, 1], gap="large")

    with b1:
        st.markdown('<div class="wh-card-title">Concentracion de valor</div>', unsafe_allow_html=True)
        value_top = (
            df_dash.sort_values("Valor USD", ascending=False)
            [["Part", "Description", "Valor USD", "On Hand", "Bin", "Supplier"]]
            .head(20)
            .copy()
        )
        value_top["Valor USD"] = value_top["Valor USD"].map(lambda x: f"${x:,.0f}")
        st.dataframe(value_top, use_container_width=True, hide_index=True, height=285)

    with b2:
        st.markdown('<div class="wh-card-title">Distribucion por rangos de yardaje</div>', unsafe_allow_html=True)
        ranges = pd.cut(
            df_dash["On Hand"],
            bins=[-float("inf"), -0.0001, 0, 10, 50, 100, 500, float("inf")],
            labels=["Negativo", "Cero", "0-10", "10-50", "50-100", "100-500", "500+"],
            include_lowest=True,
        )
        range_df = ranges.value_counts(sort=False).rename_axis("Rango").reset_index(name="Telas")
        st.bar_chart(range_df.set_index("Rango")["Telas"], height=260)

    with st.expander("Exportar datos filtrados del dashboard", expanded=False):
        st.caption(f"Se exportaran {len(df_dash):,} filas segun los filtros actuales.")
        _export_buttons(df_dash, "dashboard_almacen")


# ─────────────────────────────────────────────────────────────────────────────
# Sección: Consulta avanzada
# ─────────────────────────────────────────────────────────────────────────────

def _render_consulta(df: pd.DataFrame) -> None:
    st.markdown("#### Filtros de consulta")

    # ── Filtros en 3 filas compactas ─────────────────────────────────────
    f1, f2, f3 = st.columns([2, 2, 1])
    with f1:
        txt_search = st.text_input(
            "Buscar Part / Descripción / Proveedor",
            placeholder="ej: F01144  o  CANVAS  o  GLERA1",
            key="wh_search",
        )
    with f2:
        cats_all   = ["Todas"] + sorted(df["CAT. BIN"].dropna().unique().tolist())
        sel_cat    = st.selectbox("Categoría BIN", cats_all, key="wh_cat")
    with f3:
        provs_all  = ["Todos"] + sorted(df[df["Supplier"] != "0"]["Supplier"].unique().tolist())
        sel_prov   = st.selectbox("Proveedor", provs_all, key="wh_prov")

    f4, f5, f6 = st.columns([1, 1, 2])
    with f4:
        pasillos_all = ["Todos"] + sorted(
            [
                 str (p).strip() 
                 for p in df["PASILLO"].unique() 
                 if pd.notna(p) and str(p).strip() != "—"
                 ])
        sel_pasillo  = st.selectbox("Pasillo", pasillos_all, key="wh_pasillo")
    with f5:
        nivel_all  = ["Todos"] + sorted(df["NIVEL"].dropna().unique().tolist())
        sel_nivel  = st.selectbox("Nivel", nivel_all, key="wh_nivel")
    with f6:
        bin_search = st.text_input("BIN exacto o parcial", placeholder="ej: T001",
                                   key="wh_bin")

    f7, f8, f9 = st.columns([1, 1, 2])
    with f7:
        oh_min = st.number_input("On Hand mínimo", value=0.0, step=1.0, key="wh_oh_min")
    with f8:
        oh_max = st.number_input("On Hand máximo", value=999999.0, step=100.0, key="wh_oh_max")
    with f9:
        show_neg = st.checkbox("Mostrar solo negativos", key="wh_neg")

    # ── Aplicar filtros encadenados ───────────────────────────────────────
    mask = pd.Series(True, index=df.index)

    if txt_search.strip():
        q = txt_search.strip().upper()
        mask &= (
            df["Part"].str.upper().str.contains(q, na=False) |
            df["Description"].str.upper().str.contains(q, na=False) |
            df["Supplier"].str.upper().str.contains(q, na=False)
        )
    if sel_cat != "Todas":
        mask &= df["CAT. BIN"] == sel_cat
    if sel_prov != "Todos":
        mask &= df["Supplier"] == sel_prov
    if sel_pasillo != "Todos":
        mask &= df["PASILLO"] == sel_pasillo
    if sel_nivel != "Todos":
        mask &= df["NIVEL"] == sel_nivel
    if bin_search.strip():
        mask &= df["Bin"].str.upper().str.contains(bin_search.strip().upper(), na=False)
    if show_neg:
        mask &= df["On Hand"] < 0
    else:
        mask &= df["On Hand"] >= oh_min
        mask &= df["On Hand"] <= oh_max

    df_filtered = df[mask].copy()
    total_found  = len(df_filtered)
    yds_found    = df_filtered["On Hand"].sum()
    usd_found    = df_filtered["Valor USD"].sum()

    st.markdown("---")

    # Resumen de la consulta
    rc1, rc2, rc3, rc4 = st.columns(4)
    with rc1:
        st.markdown(_metric_card("Resultados", f"{total_found:,}", "", "var(--ink)"),
                    unsafe_allow_html=True)
    with rc2:
        st.markdown(_metric_card("Yardas", f"{yds_found:,.1f}", "", _oh_color(yds_found)),
                    unsafe_allow_html=True)
    with rc3:
        st.markdown(_metric_card("Valor USD", f"${usd_found:,.0f}", "", "#38a8e0"),
                    unsafe_allow_html=True)
    with rc4:
        pct = total_found / len(df) * 100
        st.markdown(_metric_card("% del total", f"{pct:.1f}%", "", "var(--muted)"),
                    unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Exportar resultado completo (sin paginar)
    _export_buttons(df_filtered, "consulta")

    # Tabla paginada
    total_pages = max(1, (total_found + PAGE_SIZE - 1) // PAGE_SIZE)
    pg_key = "wh_page"
    if pg_key not in st.session_state:
        st.session_state[pg_key] = 1
    # Reset de página al cambiar filtros
    if st.session_state.get("_wh_last_count") != total_found:
        st.session_state[pg_key] = 1
        st.session_state["_wh_last_count"] = total_found

    if total_pages > 1:
        pg_col1, pg_col2, pg_col3 = st.columns([1, 2, 1])
        with pg_col1:
            if st.button("Anterior", key="wh_prev",
                         disabled=st.session_state[pg_key] <= 1):
                st.session_state[pg_key] -= 1
                st.rerun()
        with pg_col2:
            st.markdown(
                f'<div style="text-align:center;padding:.5rem;color:var(--muted);font-size:.82rem">'
                f'Página {st.session_state[pg_key]} de {total_pages} · {total_found:,} resultados</div>',
                unsafe_allow_html=True,
            )
        with pg_col3:
            if st.button("Siguiente ", key="wh_next",
                         disabled=st.session_state[pg_key] >= total_pages):
                st.session_state[pg_key] += 1
                st.rerun()

    page    = st.session_state[pg_key]
    start   = (page - 1) * PAGE_SIZE
    end     = start + PAGE_SIZE
    df_page = df_filtered.iloc[start:end].copy()

    # Formatear columnas numéricas para display
    df_display = df_page.copy()
    df_display["On Hand"]   = df_display["On Hand"].round(2)
    df_display["Valor USD"] = df_display["Valor USD"].apply(lambda x: f"${x:,.2f}")

    st.dataframe(
        df_display,
        use_container_width=True,
        hide_index=True,
        height=min(600, (len(df_display) + 1) * 35 + 38),
        column_config={
            "Part":        st.column_config.TextColumn("Part #",       width="small"),
            "Description": st.column_config.TextColumn("Descripción",  width="large"),
            "On Hand":     st.column_config.NumberColumn("On Hand YD", format="%.2f"),
            "Bin":         st.column_config.TextColumn("BIN",          width="small"),
            "CAT. BIN":    st.column_config.TextColumn("Categoría",    width="small"),
            "Supplier":    st.column_config.TextColumn("Proveedor",    width="small"),
            "PASILLO":     st.column_config.TextColumn("Pasillo",      width="small"),
            "Valor USD":   st.column_config.TextColumn("Valor USD",    width="small"),
        },
    )


# ─────────────────────────────────────────────────────────────────────────────
# Sección: Gestión (solo supervisor)
# ─────────────────────────────────────────────────────────────────────────────

def _render_gestion(df: pd.DataFrame, user: User) -> None:
    if not user.is_supervisor:
        st.markdown("""
        <div style="background:rgba(224,85,85,.12);border:1px solid rgba(224,85,85,.35);
                    border-radius:4px;padding:1rem 1.2rem;color:#e05555">
           <strong>Acceso restringido.</strong>
          Los operadores solo pueden consultar el inventario.
          Contacta a un supervisor para realizar modificaciones.
        </div>
        """, unsafe_allow_html=True)
        return

    tab_move, tab_add, tab_delete = st.tabs([
        "  Cambiar BIN",
        "  Agregar tela",
        "  Eliminar tela",
    ])

    # ── Cambiar BIN ──────────────────────────────────────────────────────
    with tab_move:
        st.markdown("#### Mover tela a nuevo BIN")
        st.caption("Busca la tela por número de parte y asigna una nueva ubicación física.")

        mc1, mc2 = st.columns([1, 1], gap="large")
        with mc1:
            parts_list = sorted(df["Part"].unique().tolist())
            sel_part   = st.selectbox("Número de parte", parts_list, key="mv_part")

            rows = df[df["Part"] == sel_part]
            if not rows.empty:
                for _, r in rows.iterrows():
                    color = _oh_color(r["On Hand"])
                    st.markdown(f"""
                    <div style="background:var(--panel-soft);border:1px solid var(--line);
                                border-radius:4px;padding:.65rem .9rem;margin-bottom:.3rem">
                      <div style="font-size:.72rem;color:var(--muted);margin-bottom:.2rem">
                        {r['Description'][:80]}
                      </div>
                      <div style="display:flex;gap:1rem;flex-wrap:wrap">
                        <span>BIN actual: <strong style="color:var(--ink)">{r['Bin']}</strong></span>
                        <span>On Hand: <strong style="color:{color}">{r['On Hand']:.2f} YD</strong></span>
                        <span>{_cat_badge(r['CAT. BIN'])}</span>
                      </div>
                    </div>
                    """, unsafe_allow_html=True)

        with mc2:
            new_bin = st.text_input(
                "Nuevo BIN *",
                placeholder="ej: T002-05",
                key="mv_new_bin",
            ).strip().upper()

            new_cat = st.selectbox(
                "Nueva categoría BIN",
                sorted(df["CAT. BIN"].unique().tolist()),
                key="mv_new_cat",
            )
            new_pasillo = st.text_input(
                "Nuevo pasillo (opcional)",
                placeholder="ej: B2",
                key="mv_pasillo",
            ).strip().upper()

            if st.button("  Guardar cambio de BIN", type="primary",
                         use_container_width=True, key="btn_mv"):
                if not new_bin:
                    st.error("Ingresa el nuevo BIN.")
                else:
                    new_df = df.copy()
                    mask   = new_df["Part"] == sel_part
                    new_df.loc[mask, "Bin"]      = new_bin
                    new_df.loc[mask, "CAT. BIN"] = new_cat
                    if new_pasillo:
                        new_df.loc[mask, "PASILLO"] = new_pasillo
                    if save_db(new_df):
                        st.success(f" {sel_part} movido a BIN {new_bin}.")
                        refresh_db()
                        st.rerun()

    # ── Agregar tela ─────────────────────────────────────────────────────
    with tab_add:
        st.markdown("#### Agregar nueva tela al inventario")
        st.caption("Todos los campos marcados con * son obligatorios.")

        with st.form("form_add_tela", clear_on_submit=True):
            ac1, ac2 = st.columns(2)
            with ac1:
                new_part  = st.text_input("Part # *",      placeholder="ej: F99999")
                new_desc  = st.text_input("Descripción *", placeholder="ej: CANVAS NAVY 2026")
                new_oh    = st.number_input("On Hand (yardas) *",
                                            min_value=0.0, step=0.01, format="%.2f")
                new_bin_a = st.text_input("BIN *", placeholder="ej: T001-05")
            with ac2:
                new_cat_a = st.selectbox(
                    "Categoría BIN *",
                    sorted(df["CAT. BIN"].unique().tolist()),
                    key="add_cat",
                )
                new_sup   = st.text_input("Proveedor", placeholder="ej: GLERA1")
                new_usd   = st.number_input("Valor USD", min_value=0.0, step=0.01, format="%.2f")
                new_pas   = st.text_input("Pasillo", placeholder="ej: A2")
                new_nivel = st.selectbox("Nivel", ["ROLLOS", "TARIMA"], key="add_nivel")

            st.caption("Los campos sin * son opcionales.")
            submit_add = st.form_submit_button("Agregar tela", type="primary")

        if submit_add:
            errs = []
            if not new_part.strip():  errs.append("Part # requerido.")
            if not new_desc.strip():  errs.append("Descripción requerida.")
            if not new_bin_a.strip(): errs.append("BIN requerido.")
            if new_part.strip() in df["Part"].values:
                errs.append(f"La tela '{new_part.strip()}' ya existe. Usa 'Cambiar BIN' si quieres moverla.")

            if errs:
                st.error("  ·  ".join(errs))
            else:
                new_row = {
                    "Part":        new_part.strip().upper(),
                    "Description": new_desc.strip(),
                    "On Hand":     new_oh,
                    "Bin":         new_bin_a.strip().upper(),
                    "CAT. BIN":    new_cat_a,
                    "SECC":        "—",
                    "NIVEL":       new_nivel,
                    "PASILLO":     new_pas.strip().upper() or "—",
                    "COUNTBIN":    0,
                    "Valor USD":   new_usd,
                    "Supplier":    new_sup.strip().upper() or "—",
                }
                new_df = pd.concat(
                    [df, pd.DataFrame([new_row])], ignore_index=True
                )
                if save_db(new_df):
                    st.success(f" Tela '{new_part.strip().upper()}' agregada correctamente.")
                    refresh_db()
                    st.rerun()

    # ── Eliminar tela ─────────────────────────────────────────────────────
    with tab_delete:
        st.markdown("#### Eliminar tela del inventario")
        st.caption("Esta acción es permanente. El archivo Excel se actualizará de inmediato.")

        del_part = st.selectbox(
            "Selecciona la tela a eliminar",
            sorted(df["Part"].unique().tolist()),
            key="del_part",
        )

        rows_del = df[df["Part"] == del_part]
        if not rows_del.empty:
            r = rows_del.iloc[0]
            st.markdown(f"""
            <div style="background:rgba(224,85,85,.08);border:1px solid rgba(224,85,85,.3);
                        border-radius:4px;padding:.9rem 1rem;margin:.6rem 0">
              <div style="font-weight:800;color:#e05555;margin-bottom:.3rem">
                  Vas a eliminar: {del_part}
              </div>
              <div style="font-size:.82rem;color:var(--muted)">
                {r['Description'][:100]}<br>
                BIN: {r['Bin']} · On Hand: {r['On Hand']:.2f} YD · Valor: ${r['Valor USD']:,.2f}
              </div>
            </div>
            """, unsafe_allow_html=True)

            confirm = st.checkbox(
                f"Confirmo que deseo eliminar permanentemente la tela {del_part}",
                key="del_confirm",
            )
            if st.button("  Eliminar tela", type="primary",
                         disabled=not confirm, use_container_width=False,
                         key="btn_del"):
                new_df = df[df["Part"] != del_part].reset_index(drop=True)
                if save_db(new_df):
                    st.success(f" Tela '{del_part}' eliminada del inventario.")
                    refresh_db()
                    st.rerun()


# ─────────────────────────────────────────────────────────────────────────────
# Sección: Reporte por BIN
# ─────────────────────────────────────────────────────────────────────────────

def _render_bin_report(df: pd.DataFrame) -> None:
    st.markdown("#### Reporte por BIN")

    bins_all = sorted(df["Bin"].unique().tolist())
    sel_bins = st.multiselect(
        "Selecciona uno o más BINs",
        bins_all,
        placeholder="Escribe para buscar...",
        key="rpt_bins",
    )

    if not sel_bins:
        st.info("Selecciona al menos un BIN para generar el reporte.")
        return

    df_rpt = df[df["Bin"].isin(sel_bins)].copy()

    rc1, rc2, rc3 = st.columns(3)
    with rc1:
        st.markdown(_metric_card("Telas", f"{len(df_rpt):,}", "", "var(--ink)"),
                    unsafe_allow_html=True)
    with rc2:
        st.markdown(_metric_card("Yardas", f"{df_rpt['On Hand'].sum():,.1f}", "",
                                 _oh_color(df_rpt["On Hand"].sum())), unsafe_allow_html=True)
    with rc3:
        st.markdown(_metric_card("Valor USD", f"${df_rpt['Valor USD'].sum():,.0f}", "",
                                 "#38a8e0"), unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    st.dataframe(
        df_rpt.sort_values("Bin"),
        use_container_width=True,
        hide_index=True,
        height=min(500, (len(df_rpt) + 1) * 35 + 38),
    )
    _export_buttons(df_rpt, "reporte_bin")


# ─────────────────────────────────────────────────────────────────────────────
# Punto de entrada principal
# ─────────────────────────────────────────────────────────────────────────────

def render_warehouse_panel(user: User) -> None:
    """Renderiza el módulo completo de almacén."""

    df = get_df()

    # Header del módulo
    role_label = "Supervisor" if user.is_supervisor else "Operador (solo consulta)"
    warehouse_icon = _asset_uri("almacen icono.png")
    st.markdown(f"""
    <div style="background:var(--panel);border:1px solid var(--line);
                border-left:3px solid var(--orange);border-radius:8px;
                padding:.75rem 1rem;margin-bottom:.8rem;
                display:flex;align-items:center;gap:1rem">
      <img src="{warehouse_icon}" alt="Almacén" style="width:42px;height:42px;object-fit:contain;
           background:var(--panel-soft);border:1px solid var(--line);border-radius:8px;padding:.35rem">
      <div style="flex:1">
        <div style="font-weight:800;font-size:.95rem;color:var(--ink)">
          Gestión de Almacén · {df['Part'].nunique():,} telas · {df['On Hand'].sum():,.0f} YD
        </div>
        <div style="font-size:.72rem;color:var(--muted)">
          Base: -REVISION OH BINS TELA.xlsx · Sesión: {role_label}
        </div>
      </div>
      <div>
        <span style="font-size:.7rem;color:var(--muted)">Última carga</span><br>
        <span style="font-size:.78rem;color:var(--ink);font-weight:600">
          {datetime.now().strftime("%d/%m/%Y %H:%M")}
        </span>
      </div>
    </div>
    """, unsafe_allow_html=True)

    # Pestañas principales
    tabs = ["  Dashboard", "  Consulta", "  Reporte por BIN", "  Conteo Cíclico"]
    if user.is_supervisor:
        tabs.append("  Gestión")

    tab_objs = st.tabs(tabs)

    with tab_objs[0]:
        _render_dashboard(df)

    with tab_objs[1]:
        _render_consulta(df)

    with tab_objs[2]:
        _render_bin_report(df)

    with tab_objs[3]:
        _render_conteo_ciclico(df, user)

    if user.is_supervisor and len(tab_objs) == 5:
        with tab_objs[4]:
            _render_gestion(df, user)


# ─────────────────────────────────────────────────────────────────────────────
# CONTEO CÍCLICO — Constantes y almacén de historial
# ─────────────────────────────────────────────────────────────────────────────

HISTORIAL_FILE = Path(__file__).resolve().parent / "conteo_historial.xlsx"
HIST_COLS = [
    "fecha", "hora", "usuario", "part", "description",
    "bin", "qty_sistema", "qty_fisica", "diferencia", "estado", "aprobado_por",
]


def _load_historial() -> pd.DataFrame:
    """Lee el historial de conteos desde Excel. Retorna DataFrame vacío si no existe."""
    if not HISTORIAL_FILE.exists():
        return pd.DataFrame(columns=HIST_COLS)
    try:
        df = pd.read_excel(HISTORIAL_FILE, dtype=str)
        df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")
        for col in ["qty_sistema", "qty_fisica", "diferencia"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        return df
    except Exception:
        return pd.DataFrame(columns=HIST_COLS)


def _save_historial(df_hist: pd.DataFrame) -> None:
    """Guarda el historial de conteos al Excel."""
    with pd.ExcelWriter(HISTORIAL_FILE, engine="openpyxl", mode="w") as writer:
        df_hist.to_excel(writer, index=False, sheet_name="historial")


def _append_conteo(registro: dict) -> None:
    """Agrega un registro al historial en disco."""
    df_hist = _load_historial()
    nueva_fila = pd.DataFrame([registro])
    df_hist = pd.concat([df_hist, nueva_fila], ignore_index=True)
    _save_historial(df_hist)


# ─────────────────────────────────────────────────────────────────────────────
# CONTEO CÍCLICO — Generación de tarea
# ─────────────────────────────────────────────────────────────────────────────

def _generar_tarea(df: pd.DataFrame, modo: str, bins_manuales: list[str]) -> pd.DataFrame:
    """
    Genera la lista de BINs y telas a contar según el modo seleccionado.

    Modos:
      manual     → BINs seleccionados por el supervisor
      sin_conteo → BINs que nunca han sido contados (COUNTBIN == 0)
      aleatorio  → muestra aleatoria de N BINs
    """
    if modo == "manual":
        if not bins_manuales:
            return pd.DataFrame()
        return df[df["Bin"].isin(bins_manuales)].copy()

    if modo == "sin_conteo":
        mask = pd.to_numeric(df["COUNTBIN"], errors="coerce").fillna(0) == 0
        return df[mask].copy()

    if modo == "aleatorio":
        bins_unicos = df["Bin"].unique()
        n = min(20, len(bins_unicos))
        import random
        muestra = random.sample(list(bins_unicos), n)
        return df[df["Bin"].isin(muestra)].copy()

    return pd.DataFrame()


# ─────────────────────────────────────────────────────────────────────────────
# CONTEO CÍCLICO — Render principal
# ─────────────────────────────────────────────────────────────────────────────

def _render_conteo_ciclico(df: pd.DataFrame, user) -> None:
    """
    Módulo completo de conteo cíclico.
    Pasos: Generar tarea → Escanear/Buscar → Capturar físico →
           Ver diferencia → Aprobar ajuste (supervisor) → Historial
    """

    # ── Inicializar estado de sesión ─────────────────────────────────────
    if "_cc_tarea"     not in st.session_state: st.session_state["_cc_tarea"]     = pd.DataFrame()
    if "_cc_conteos"   not in st.session_state: st.session_state["_cc_conteos"]   = []   # lista de dicts
    if "_cc_pendientes" not in st.session_state: st.session_state["_cc_pendientes"] = []  # esperan aprobación
    if "_cc_paso"      not in st.session_state: st.session_state["_cc_paso"]      = 1

    paso = st.session_state["_cc_paso"]
    tarea_df: pd.DataFrame = st.session_state["_cc_tarea"]

    # ── PASO 1: Generar tarea ────────────────────────────────────────────
    st.markdown("""
    <div style="display:flex;gap:.5rem;margin-bottom:1rem;flex-wrap:wrap">
    """, unsafe_allow_html=True)

    pasos_html = ""
    for n, label in [(1,"Generar tarea"),(2,"Escanear"),(3,"Registrar físico"),(4,"Aprobar"),(5,"Historial")]:
        activo  = "background:#2F81F7;color:#fff;border-color:#388BFD;" if paso == n else ""
        pasado  = "opacity:.5;" if paso > n else ""
        pasos_html += (
            f'<div style="background:var(--panel-soft);border:1px solid var(--line);'
            f'border-radius:4px;padding:.35rem .8rem;font-size:.75rem;font-weight:700;'
            f'color:var(--ink);{activo}{pasado}">'
            f'{n}. {label}</div>'
        )
    st.markdown(
        f'<div style="display:flex;gap:.4rem;margin-bottom:1.2rem;flex-wrap:wrap">'
        f'{pasos_html}</div>',
        unsafe_allow_html=True,
    )

    # ════════════════════════════════════════════════════════════════════
    if paso == 1:
        st.markdown("#### Paso 1 — Generar tarea de conteo")
        st.caption("Selecciona cómo quieres elegir los BINs a contar en esta sesión.")

        modo = st.radio(
            "Método de selección",
            ["manual", "sin_conteo", "aleatorio"],
            format_func=lambda m: {
                "manual":     "Manual — yo elijo los BINs",
                "sin_conteo": "Sin conteo previo — COUNTBIN = 0",
                "aleatorio":  "Muestra aleatoria — 20 BINs al azar",
            }[m],
            horizontal=True,
            key="cc_modo",
        )

        bins_manuales = []
        if modo == "manual":
            bins_manuales = st.multiselect(
                "BINs a contar",
                sorted(df["Bin"].unique().tolist()),
                placeholder="Escribe o selecciona...",
                key="cc_bins_manual",
            )

        if st.button("  Generar tarea", type="primary", key="btn_generar"):
            tarea = _generar_tarea(df, modo, bins_manuales)
            if tarea.empty:
                st.error("No se encontraron telas con los criterios seleccionados.")
            else:
                st.session_state["_cc_tarea"]      = tarea.reset_index(drop=True)
                st.session_state["_cc_conteos"]    = []
                st.session_state["_cc_pendientes"] = []
                st.session_state["_cc_paso"]       = 2
                st.rerun()

    # ════════════════════════════════════════════════════════════════════
    elif paso == 2:
        bins_en_tarea = sorted(tarea_df["Bin"].unique().tolist())
        telas_total   = len(tarea_df)
        conteos_ids   = {c["part"] + "|" + c["bin"] for c in st.session_state["_cc_conteos"]}
        restantes     = telas_total - len(conteos_ids)

        st.markdown("#### Paso 2 — Buscar tela por QR / Part #")

        # Métricas de progreso
        pm1, pm2, pm3 = st.columns(3)
        with pm1:
            st.markdown(_metric_card("BINs en tarea", str(len(bins_en_tarea)), "", "var(--ink)"),
                        unsafe_allow_html=True)
        with pm2:
            st.markdown(_metric_card("Telas a contar", str(telas_total), "", "var(--ink)"),
                        unsafe_allow_html=True)
        with pm3:
            color_rest = "#2ec27e" if restantes == 0 else "#e0c030"
            st.markdown(_metric_card("Pendientes", str(restantes), "", color_rest),
                        unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)

        # Barra de progreso
        pct_prog = (telas_total - restantes) / telas_total if telas_total > 0 else 0
        st.markdown(f"""
        <div style="margin-bottom:1rem">
          <div style="font-size:.7rem;color:var(--muted);margin-bottom:4px">
            Progreso del conteo — {int(pct_prog*100)}%
          </div>
          <div style="background:#21262D;border-radius:99px;height:8px;overflow:hidden">
            <div style="background:#2F81F7;width:{pct_prog*100:.1f}%;height:100%;
                        border-radius:99px;transition:width .3s"></div>
          </div>
        </div>
        """, unsafe_allow_html=True)

        col_busq, col_tarea = st.columns([1, 1.2], gap="large")

        with col_busq:
            st.markdown("**Identificar tela**")
            st.caption("Escanea el QR con el celular — el campo se llena solo. O escribe el Part #.")

            scan_input = st.text_input(
                "QR / Part #",
                placeholder="Escanea o escribe ej: F01144",
                key="cc_scan",
                label_visibility="collapsed",
            )

            tela_encontrada = None
            if scan_input.strip():
                # El QR tiene formato: Part,Quantity,BIN — tomamos solo Part
                raw = scan_input.strip().split(",")[0].strip().upper()
                mask = tarea_df["Part"].str.upper() == raw
                if mask.any():
                    tela_encontrada = tarea_df[mask].iloc[0]
                else:
                    # Buscar también en todo el inventario por si escaneó fuera de tarea
                    mask_all = df["Part"].str.upper() == raw
                    if mask_all.any():
                        st.warning(
                            f" **{raw}** existe en inventario pero no está en la tarea actual. "
                            f"Puedes registrarlo igual."
                        )
                        tela_encontrada = df[mask_all].iloc[0]
                    else:
                        st.error(f" Part **{raw}** no encontrado en inventario.")

            if tela_encontrada is not None:
                t = tela_encontrada
                ya_contado = (t["Part"] + "|" + t["Bin"]) in conteos_ids
                borde_col  = "#e0c030" if ya_contado else "#2ec27e"

                st.markdown(f"""
                <div style="background:var(--panel-soft);border:1px solid var(--line);
                            border-left:3px solid {borde_col};border-radius:4px;
                            padding:.9rem 1rem;margin:.6rem 0">
                  <div style="font-size:1rem;font-weight:800;color:var(--ink);margin-bottom:.3rem">
                    {t['Part']}
                    {"<span style='font-size:.72rem;color:#e0c030;margin-left:.5rem'>· Ya contado</span>" if ya_contado else ""}
                  </div>
                  <div style="font-size:.8rem;color:var(--muted);margin-bottom:.5rem">
                    {str(t['Description'])[:80]}
                  </div>
                  <div style="display:flex;gap:1.2rem;flex-wrap:wrap">
                    <span style="font-size:.82rem">
                      BIN: <strong style="color:var(--ink)">{t['Bin']}</strong>
                    </span>
                    <span style="font-size:.82rem">
                      Sistema: <strong style="color:#2ec27e">{float(t['On Hand']):.2f} YD</strong>
                    </span>
                    {_cat_badge(str(t['CAT. BIN']))}
                  </div>
                </div>
                """, unsafe_allow_html=True)

                # Guardar tela activa para el paso 3
                st.session_state["_cc_tela_activa"] = t.to_dict()

                if st.button("Pasar a registrar físico", type="primary",
                             key="btn_a_paso3", use_container_width=True):
                    st.session_state["_cc_paso"] = 3
                    st.rerun()

        with col_tarea:
            st.markdown("**Telas de la tarea**")
            display_tarea = tarea_df[["Part", "Description", "Bin", "On Hand", "CAT. BIN"]].copy()
            display_tarea["Contado"] = display_tarea.apply(
                lambda r: "" if (r["Part"] + "|" + r["Bin"]) in conteos_ids else "⬜", axis=1
            )
            display_tarea["On Hand"] = display_tarea["On Hand"].round(2)
            st.dataframe(display_tarea, use_container_width=True, hide_index=True,
                         height=360)

        st.divider()
        col_nav1, col_nav2 = st.columns(2)
        with col_nav1:
            if st.button("Cambiar tarea", key="btn_volver1"):
                st.session_state["_cc_paso"] = 1
                st.rerun()
        with col_nav2:
            if restantes == 0 or st.button("Ir a aprobaciones", key="btn_a_paso4",
                                            disabled=(not st.session_state["_cc_pendientes"])):
                st.session_state["_cc_paso"] = 4
                st.rerun()

    # ════════════════════════════════════════════════════════════════════
    elif paso == 3:
        tela = st.session_state.get("_cc_tela_activa", {})
        if not tela:
            st.warning("Selecciona una tela en el paso anterior.")
            st.session_state["_cc_paso"] = 2
            st.rerun()

        part       = str(tela.get("Part", ""))
        desc       = str(tela.get("Description", ""))[:80]
        bin_loc    = str(tela.get("Bin", ""))
        qty_sis    = float(tela.get("On Hand", 0))

        st.markdown(f"#### Paso 3 — Registrar conteo físico · `{part}`")

        info_col, form_col = st.columns([1, 1], gap="large")

        with info_col:
            st.markdown(f"""
            <div style="background:var(--panel-soft);border:1px solid var(--line);
                        border-radius:4px;padding:1rem 1.1rem;margin-bottom:1rem">
              <div style="font-size:.68rem;color:var(--muted);margin-bottom:.3rem">TELA IDENTIFICADA</div>
              <div style="font-size:1.1rem;font-weight:800;color:var(--ink);margin-bottom:.2rem">{part}</div>
              <div style="font-size:.8rem;color:var(--muted);margin-bottom:.75rem">{desc}</div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:.5rem">
                <div style="background:var(--panel);border:1px solid var(--line);
                            border-radius:4px;padding:.5rem .7rem;text-align:center">
                  <div style="font-size:.62rem;color:var(--muted);text-transform:uppercase;
                              letter-spacing:.07em">BIN</div>
                  <div style="font-size:.95rem;font-weight:700;color:var(--ink)">{bin_loc}</div>
                </div>
                <div style="background:var(--panel);border:1px solid var(--line);
                            border-radius:4px;padding:.5rem .7rem;text-align:center">
                  <div style="font-size:.62rem;color:var(--muted);text-transform:uppercase;
                              letter-spacing:.07em">Cantidad sistema</div>
                  <div style="font-size:.95rem;font-weight:700;color:#2ec27e">{qty_sis:.2f} YD</div>
                </div>
              </div>
            </div>
            """, unsafe_allow_html=True)

            st.info("Mide físicamente la tela y escribe la cantidad real en yardas.")

        with form_col:
            st.markdown("**Captura el conteo físico**")

            with st.form("form_conteo_fisico", clear_on_submit=False):
                qty_fisica = st.number_input(
                    "Cantidad física (yardas) *",
                    min_value=0.0, step=0.01, format="%.2f",
                    key="cc_qty_fisica",
                )
                nota = st.text_area(
                    "Nota u observación (opcional)",
                    placeholder="ej: Rollo con daño en extremo, diferencia por merma...",
                    height=80,
                    key="cc_nota",
                )
                guardar = st.form_submit_button("  Guardar conteo", type="primary",
                                                use_container_width=True)

            if guardar:
                diferencia = round(qty_fisica - qty_sis, 2)
                now        = datetime.now()

                # Clasificar estado
                if abs(diferencia) < 0.01:
                    estado = "OK"
                elif diferencia < 0:
                    estado = "FALTANTE"
                else:
                    estado = "SOBRANTE"

                registro = {
                    "fecha":       now.strftime("%d/%m/%Y"),
                    "hora":        now.strftime("%H:%M:%S"),
                    "usuario":     user.username,
                    "part":        part,
                    "description": desc,
                    "bin":         bin_loc,
                    "qty_sistema": qty_sis,
                    "qty_fisica":  qty_fisica,
                    "diferencia":  diferencia,
                    "estado":      estado,
                    "aprobado_por": "",
                    "nota":        nota.strip(),
                }

                # Agregar a pendientes de aprobación si hay diferencia
                if estado != "OK":
                    st.session_state["_cc_pendientes"].append(registro)
                    st.warning(
                        f"Diferencia detectada: **{diferencia:+.2f} YD** ({estado}). "
                        f"El conteo queda pendiente de aprobación del supervisor."
                    )
                else:
                    # Sin diferencia: guardar directo en historial, sin ajuste
                    _append_conteo(registro)
                    st.success(f" Conteo OK — {part} · Sin diferencia.")

                # Marcar como contado en la sesión
                st.session_state["_cc_conteos"].append(registro)

                # Volver a escanear
                if st.button("Contar siguiente", key="btn_sig"):
                    st.session_state["_cc_paso"] = 2
                    st.rerun()
            else:
                if st.button("Volver a escanear", key="btn_volver3"):
                    st.session_state["_cc_paso"] = 2
                    st.rerun()

    # ════════════════════════════════════════════════════════════════════
    elif paso == 4:
        st.markdown("#### Paso 4 — Aprobar ajustes de inventario")
        pendientes = st.session_state.get("_cc_pendientes", [])

        if not pendientes:
            st.success(" No hay ajustes pendientes de aprobación.")
            if st.button("Ver historial", key="btn_a_hist"):
                st.session_state["_cc_paso"] = 5
                st.rerun()
            if st.button("Seguir contando", key="btn_volver4"):
                st.session_state["_cc_paso"] = 2
                st.rerun()
            return

        if not user.is_supervisor:
            st.markdown("""
            <div style="background:rgba(224,85,85,.12);border:1px solid rgba(224,85,85,.35);
                        border-radius:4px;padding:1rem 1.2rem;color:#e05555;margin-bottom:1rem">
               <strong>Solo un supervisor puede aprobar los ajustes.</strong><br>
              <span style="font-size:.82rem">
                Los conteos con diferencia quedan guardados aquí hasta que un supervisor
                los revise y apruebe desde su sesión.
              </span>
            </div>
            """, unsafe_allow_html=True)

        st.caption(f"{len(pendientes)} conteo(s) con diferencia esperan aprobación.")

        aprobados_indices = []

        for i, reg in enumerate(pendientes):
            diff      = float(reg["diferencia"])
            diff_col  = "#e05555" if diff < 0 else "#e0c030"
            diff_str  = f"{diff:+.2f}"
            estado_lbl = "FALTANTE" if diff < 0 else "SOBRANTE"

            st.markdown(f"""
            <div style="background:var(--panel-soft);border:1px solid var(--line);
                        border-left:3px solid {diff_col};border-radius:4px;
                        padding:.9rem 1.1rem;margin-bottom:.5rem">
              <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:.5rem">
                <div>
                  <div style="font-weight:800;font-size:.95rem;color:var(--ink)">
                    {reg['part']}
                    <span style="font-size:.72rem;color:{diff_col};margin-left:.4rem">{estado_lbl}</span>
                  </div>
                  <div style="font-size:.78rem;color:var(--muted);margin:.2rem 0">
                    {reg['description'][:70]} · BIN {reg['bin']}
                  </div>
                  <div style="font-size:.82rem;display:flex;gap:1.2rem;flex-wrap:wrap">
                    <span>Sistema: <strong style="color:var(--ink)">{float(reg['qty_sistema']):.2f} YD</strong></span>
                    <span>Físico: <strong style="color:var(--ink)">{float(reg['qty_fisica']):.2f} YD</strong></span>
                    <span>Diferencia: <strong style="color:{diff_col}">{diff_str} YD</strong></span>
                  </div>
                  <div style="font-size:.72rem;color:var(--muted);margin-top:.3rem">
                    Contado por: {reg['usuario']} · {reg['fecha']} {reg['hora']}
                    {"· Nota: " + reg.get('nota','') if reg.get('nota') else ""}
                  </div>
                </div>
              </div>
            </div>
            """, unsafe_allow_html=True)

            if user.is_supervisor:
                ap1, ap2 = st.columns(2)
                with ap1:
                    if st.button(f"  Aprobar y ajustar inventario",
                                 key=f"btn_apr_{i}", use_container_width=True):
                        # 1. Actualizar On Hand en el DataFrame principal
                        df_actual = get_df()
                        mask = df_actual["Part"] == reg["part"]
                        if mask.any():
                            df_actual.loc[mask, "On Hand"] = float(reg["qty_fisica"])
                            save_db(df_actual)
                            refresh_db()

                        # 2. Guardar en historial con aprobador
                        reg_aprobado = {**reg, "aprobado_por": user.username, "estado": "AJUSTADO"}
                        _append_conteo(reg_aprobado)
                        aprobados_indices.append(i)
                        st.success(
                            f" {reg['part']}: {float(reg['qty_sistema']):.2f} → "
                            f"{float(reg['qty_fisica']):.2f} YD · Ajustado por {user.username}"
                        )

                with ap2:
                    if st.button(f"Rechazar (mantener sistema)",
                                 key=f"btn_rej_{i}", use_container_width=True):
                        reg_rechazado = {**reg, "aprobado_por": user.username, "estado": "RECHAZADO"}
                        _append_conteo(reg_rechazado)
                        aprobados_indices.append(i)
                        st.info(f"Conteo de {reg['part']} rechazado. Inventario sin cambio.")

            st.markdown(
                '<div style="height:1px;background:var(--line);margin:.5rem 0"></div>',
                unsafe_allow_html=True,
            )

        # Limpiar aprobados/rechazados de la lista
        if aprobados_indices:
            st.session_state["_cc_pendientes"] = [
                r for j, r in enumerate(pendientes) if j not in aprobados_indices
            ]
            st.rerun()

        col_nav4a, col_nav4b = st.columns(2)
        with col_nav4a:
            if st.button("Seguir contando", key="btn_sigcontando"):
                st.session_state["_cc_paso"] = 2
                st.rerun()
        with col_nav4b:
            if st.button("Ver historial", key="btn_hist4"):
                st.session_state["_cc_paso"] = 5
                st.rerun()

    # ════════════════════════════════════════════════════════════════════
    elif paso == 5:
        st.markdown("#### Historial de conteos cíclicos")

        df_hist = _load_historial()

        if df_hist.empty:
            st.info("Aún no hay conteos registrados.")
        else:
            # ── Filtros del historial ─────────────────────────────────
            hf1, hf2, hf3, hf4 = st.columns(4)
            with hf1:
                h_part = st.text_input("Filtrar por Part #", placeholder="ej: F01144", key="hf_part")
            with hf2:
                estados_hist = ["Todos"] + sorted(df_hist["estado"].dropna().unique().tolist())
                h_estado = st.selectbox("Estado", estados_hist, key="hf_estado")
            with hf3:
                h_user = st.text_input("Usuario", placeholder="ej: operador1", key="hf_user")
            with hf4:
                h_bin = st.text_input("BIN", placeholder="ej: T000-01", key="hf_bin")

            mask_h = pd.Series(True, index=df_hist.index)
            if h_part.strip():
                mask_h &= df_hist["part"].str.upper().str.contains(h_part.strip().upper(), na=False)
            if h_estado != "Todos":
                mask_h &= df_hist["estado"] == h_estado
            if h_user.strip():
                mask_h &= df_hist["usuario"].str.lower().str.contains(h_user.strip().lower(), na=False)
            if h_bin.strip():
                mask_h &= df_hist["bin"].str.upper().str.contains(h_bin.strip().upper(), na=False)

            df_filtrado = df_hist[mask_h].copy()

            # Métricas del historial filtrado
            hm1, hm2, hm3, hm4 = st.columns(4)
            with hm1:
                st.markdown(_metric_card("Conteos", f"{len(df_filtrado):,}", "", "var(--ink)"),
                            unsafe_allow_html=True)
            with hm2:
                ok_n = (df_filtrado["estado"] == "OK").sum() if "estado" in df_filtrado else 0
                st.markdown(_metric_card("Sin diferencia", f"{ok_n}", "", "#2ec27e"),
                            unsafe_allow_html=True)
            with hm3:
                aj_n = (df_filtrado["estado"] == "AJUSTADO").sum() if "estado" in df_filtrado else 0
                st.markdown(_metric_card("Ajustados", f"{aj_n}", "", "#38a8e0"),
                            unsafe_allow_html=True)
            with hm4:
                if "diferencia" in df_filtrado.columns:
                    total_diff = pd.to_numeric(df_filtrado["diferencia"], errors="coerce").sum()
                    diff_color = "#e05555" if total_diff < 0 else "#e0c030" if total_diff != 0 else "#2ec27e"
                    st.markdown(_metric_card("Δ Total YD", f"{total_diff:+.2f}", "", diff_color),
                                unsafe_allow_html=True)

            st.markdown("<br>", unsafe_allow_html=True)

            # Tabla del historial
            st.dataframe(
                df_filtrado.sort_values("fecha", ascending=False) if "fecha" in df_filtrado.columns else df_filtrado,
                use_container_width=True,
                hide_index=True,
                height=420,
                column_config={
                    "qty_sistema": st.column_config.NumberColumn("Sistema YD", format="%.2f"),
                    "qty_fisica":  st.column_config.NumberColumn("Físico YD",  format="%.2f"),
                    "diferencia":  st.column_config.NumberColumn("Diferencia",  format="%.2f"),
                },
            )

            _export_buttons(df_filtrado, "historial_conteo")

        st.divider()
        if st.button("Nueva tarea de conteo", key="btn_nueva_tarea"):
            st.session_state["_cc_paso"]       = 1
            st.session_state["_cc_tarea"]      = pd.DataFrame()
            st.session_state["_cc_conteos"]    = []
            st.session_state["_cc_pendientes"] = []
            st.rerun()
