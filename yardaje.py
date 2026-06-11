"""
yardaje.py — EASY WAY · Módulo de Yardaje
=======================================
Flujo:
  1. Operador captura Part # y nuevo yardaje
  2. Sistema consulta existencia en el Excel del almacén
  3. Si existe → genera etiqueta QR de retorno
  4. Al imprimir → actualiza On Hand en el Excel en tiempo real
  5. Warehouse module recarga automáticamente al detectar cambio en el archivo

QR payload: Part,NuevoYardaje,Fecha  — sin BIN
"""
from __future__ import annotations

import io
import socket
import base64
import urllib.parse
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

try:
    import qrcode
    QR_OK = True
except ImportError:
    QR_OK = False

BASE_DIR = Path(__file__).resolve().parent
DB_FILE  = BASE_DIR / "-REVISION OH BINS TELA.xlsx"

COLS_NEED = ["Part", "Description", "On Hand", "Bin", "CAT. BIN", "Supplier", "Valor USD"]


# ─────────────────────────────────────────────────────────────────────────────
# Datos
# ─────────────────────────────────────────────────────────────────────────────

def _load_db() -> pd.DataFrame:
    df = pd.read_excel(DB_FILE)
    df = df[[c for c in COLS_NEED if c in df.columns]].copy()
    df = df[df["Part"].notna()].copy()
    df["Part"]    = df["Part"].astype(str).str.strip()
    df["On Hand"] = pd.to_numeric(df["On Hand"], errors="coerce").fillna(0)
    df["Bin"]     = df["Bin"].astype(str).str.upper().str.strip()
    df.reset_index(drop=True, inplace=True)
    return df


def _buscar_tela(part: str) -> pd.Series | None:
    df   = _load_db()
    mask = df["Part"].str.upper() == part.strip().upper()
    return df[mask].iloc[0] if mask.any() else None


def _actualizar_on_hand(part: str, nuevo_yardaje: float) -> bool:
    try:
        df   = _load_db()
        mask = df["Part"].str.upper() == part.strip().upper()
        if not mask.any():
            return False
        df.loc[mask, "On Hand"] = nuevo_yardaje
        with pd.ExcelWriter(DB_FILE, engine="openpyxl", mode="w") as w:
            df.to_excel(w, index=False, sheet_name="Sheet1")
        # Forzar recarga en el módulo de almacén
        for key in ["_wh_df", "_wh_base_yds"]:
            st.session_state.pop(key, None)
        return True
    except Exception as e:
        st.error(f"Error al actualizar inventario: {e}")
        return False


# ─────────────────────────────────────────────────────────────────────────────
# QR y ZPL — sin BIN
# ─────────────────────────────────────────────────────────────────────────────

def _qr_b64(payload: str) -> str | None:
    if not QR_OK:
        return None
    try:
        qr = qrcode.QRCode(version=1,
                           error_correction=qrcode.constants.ERROR_CORRECT_M,
                           box_size=6, border=2)
        qr.add_data(payload)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#111827", back_color="#ffffff")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return None


def _make_zpl(part: str, descripcion: str, nuevo_yardaje: float, copies: int = 1) -> str:
    """
    ZPL etiqueta de retorno.
    QR payload: Part,NuevoYardaje,Fecha  — sin BIN
    """
    fecha   = datetime.now().strftime("%d/%m/%Y")
    hora    = datetime.now().strftime("%H:%M")
    payload = f"{part},{nuevo_yardaje:.2f},{fecha}"

    def s(v): return str(v).replace("^", "").replace("~", "")[:35]

    return "".join([
        "^XA",
        "^CI28",
        "^MMT",
        "^PW609",
        "^LL120",
        "^LS0",
        "^FO8,6^GB593,108,1^FS",
        f"^FO18,14^A0N,26,26^FDPART: {s(part)}^FS",
        f"^FO18,44^A0N,18,18^FD{s(descripcion)[:42]}^FS",
        f"^FO18,68^A0N,22,22^FDRETORNO: {nuevo_yardaje:.2f} YD^FS",
        f"^FO18,94^A0N,14,14^FD{fecha} {hora}^FS",
        f"^FO488,10^BQN,2,3^FDLA,{s(payload)}^FS",
        f"^PQ{max(1, int(copies))},0,1,Y",
        "^XZ",
    ])


def _send_to_printer(zpl: str, ip: str, port: int) -> tuple[bool, str]:
    try:
        with socket.create_connection((ip.strip(), int(port)), timeout=5) as sock:
            sock.sendall(zpl.encode("utf-8"))
        return True, f"Enviado a {ip}:{port}"
    except ConnectionRefusedError:
        return False, "Impresora no responde. ¿Está encendida?"
    except socket.timeout:
        return False, "Tiempo agotado. Verifica la IP y red."
    except Exception as e:
        return False, str(e)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers visuales
# ─────────────────────────────────────────────────────────────────────────────

def _card(border_color: str, content: str) -> str:
    return (
        f'<div style="background:var(--panel-soft);border:1px solid var(--line);'
        f'border-left:3px solid {border_color};border-radius:4px;'
        f'padding:.9rem 1.1rem;margin:.5rem 0">{content}</div>'
    )


def _metric(label: str, value: str, color: str = "var(--ink)") -> str:
    return (
        f'<div style="background:var(--panel-soft);border:1px solid var(--line);'
        f'border-radius:4px;padding:.7rem .9rem;text-align:center">'
        f'<div style="font-size:1.3rem;font-weight:800;color:{color};'
        f'font-family:\'JetBrains Mono\',monospace">{value}</div>'
        f'<div style="font-size:.62rem;color:var(--muted);text-transform:uppercase;'
        f'letter-spacing:.08em;margin-top:2px">{label}</div></div>'
    )


# ─────────────────────────────────────────────────────────────────────────────
# Panel principal
# ─────────────────────────────────────────────────────────────────────────────

def render_yardaje_panel(user) -> None:

    # Estado de sesión
    for key, default in [
        ("_yd_tela",      None),
        ("_yd_zpl",       None),
        ("_yd_yardaje",   0.0),
        ("_yd_impreso",   False),
        ("_yd_historial", []),
    ]:
        if key not in st.session_state:
            st.session_state[key] = default

    # Header
    st.markdown("""
    <div style="background:var(--panel);border:1px solid var(--line);
                border-left:3px solid #f08030;border-radius:4px;
                padding:.9rem 1.2rem;margin-bottom:1rem;
                display:flex;align-items:center;gap:1rem">
      <div style="font-size:1.5rem">🧵</div>
      <div>
        <div style="font-weight:800;font-size:1rem;color:var(--ink)">
          Yardaje · Etiquetas de Retorno al Almacén
        </div>
        <div style="font-size:.78rem;color:var(--muted)">
          Captura Part # y yardaje → verifica existencia → genera etiqueta QR → actualiza stock
        </div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    tab_generar, tab_historial = st.tabs(["Generar etiqueta", "Historial de retornos"])

    # ════════════════════════════════════════════════════════════════════
    # TAB 1 — Generar etiqueta
    # ════════════════════════════════════════════════════════════════════
    with tab_generar:
        col_form, col_prev = st.columns([1, 1.2], gap="large")

        with col_form:
            st.markdown("#### Captura de datos")

            with st.expander("Impresora", expanded=False):
                pc1, pc2 = st.columns(2)
                with pc1: ip   = st.text_input("IP impresora", value="192.168.1.100", key="yd_ip")
                with pc2: port = st.number_input("Puerto", value=9100, min_value=1,
                                                  max_value=65535, key="yd_port")
                copies = st.number_input("Copias", value=1, min_value=1,
                                          max_value=50, key="yd_copies")

            st.markdown("---")

            # ── Part # ──────────────────────────────────────────────────
            part_input = st.text_input(
                "Part # *",
                placeholder="Escanea QR o escribe ej: F01144",
                key="yd_part",
            ).strip().upper()

            tela = None
            if part_input:
                tela = _buscar_tela(part_input)
                if tela is not None:
                    st.markdown(_card("#2ec27e", f"""
                      <div style="font-size:.68rem;color:var(--muted);margin-bottom:.25rem">
                        TELA ENCONTRADA EN INVENTARIO
                      </div>
                      <div style="font-weight:800;font-size:.95rem;color:var(--ink)">
                        {tela['Part']}
                      </div>
                      <div style="font-size:.78rem;color:var(--muted);margin:.15rem 0 .5rem">
                        {str(tela['Description'])[:70]}
                      </div>
                      <div style="display:flex;gap:1.2rem;flex-wrap:wrap;font-size:.82rem">
                        <span>Existencia actual:
                          <strong style="color:#2ec27e">{float(tela['On Hand']):.2f} YD</strong>
                        </span>
                        <span>BIN: <strong style="color:var(--ink)">{tela['Bin']}</strong></span>
                      </div>
                    """), unsafe_allow_html=True)
                else:
                    st.markdown(_card("#e05555", f"""
                      <div style="color:#e05555;font-weight:700">
                        <strong>{part_input}</strong> no encontrado en inventario.
                      </div>
                      <div style="font-size:.78rem;color:var(--muted);margin-top:.3rem">
                        Verifica el número de parte o consulta a un supervisor.
                      </div>
                    """), unsafe_allow_html=True)

            # ── Yardaje nuevo ────────────────────────────────────────────
            nuevo_yardaje = st.number_input(
                "Nuevo yardaje (YD) *",
                min_value=0.0, step=0.01, format="%.2f",
                key="yd_qty",
                disabled=(tela is None),
            )

            # Diferencia en tiempo real
            if tela is not None:
                diff      = nuevo_yardaje - float(tela["On Hand"])
                diff_col  = "#e05555" if diff < 0 else "#2ec27e" if diff > 0 else "var(--muted)"
                diff_icon = "↓" if diff < 0 else "↑" if diff > 0 else "="
                st.markdown(f"""
                <div style="display:flex;justify-content:space-between;align-items:center;
                            padding:.55rem .8rem;background:var(--panel-soft);
                            border:1px solid var(--line);border-radius:4px;margin-top:.3rem">
                  <span style="font-size:.8rem;color:var(--muted)">
                    Diferencia con sistema
                  </span>
                  <strong style="color:{diff_col};font-family:'JetBrains Mono',monospace">
                    {diff_icon} {abs(diff):.2f} YD
                  </strong>
                </div>
                """, unsafe_allow_html=True)

            st.markdown("---")

            # ── Botón generar ────────────────────────────────────────────
            if st.button(
                "Generar etiqueta de retorno",
                type="primary",
                use_container_width=True,
                disabled=(tela is None or nuevo_yardaje <= 0),
                key="btn_generar_yd",
            ):
                zpl = _make_zpl(
                    part=tela["Part"],
                    descripcion=str(tela["Description"]),
                    nuevo_yardaje=nuevo_yardaje,
                    copies=int(copies),
                )
                st.session_state["_yd_tela"]    = tela.to_dict()
                st.session_state["_yd_zpl"]     = zpl
                st.session_state["_yd_yardaje"] = nuevo_yardaje
                st.session_state["_yd_impreso"] = False
                st.rerun()

        # ── Preview ──────────────────────────────────────────────────────
        with col_prev:
            st.markdown("#### Vista previa")

            t_activa  = st.session_state["_yd_tela"]
            zpl_activo = st.session_state["_yd_zpl"]
            yd_activo  = st.session_state["_yd_yardaje"]

            if not t_activa or not zpl_activo:
                st.markdown("""
                <div style="border:1.5px dashed var(--line);border-radius:4px;
                            padding:3rem;text-align:center;color:var(--muted)">
                  <div style="font-size:1.2rem;margin-bottom:.5rem">Etiqueta</div>
                  <div>Captura el Part # y el yardaje<br>para ver la etiqueta</div>
                </div>
                """, unsafe_allow_html=True)
            else:
                fecha_now = datetime.now().strftime("%d/%m/%Y")
                hora_now  = datetime.now().strftime("%H:%M")
                payload   = f"{t_activa['Part']},{yd_activo:.2f},{fecha_now}"
                qr_b64    = _qr_b64(payload)

                qr_html = (
                    f'<img src="data:image/png;base64,{qr_b64}" '
                    f'width="90" height="90" style="border-radius:4px">'
                    if qr_b64
                    else '<div style="width:90px;height:90px;background:#21262D;'
                         'border-radius:4px;display:inline-flex;align-items:center;'
                         'justify-content:center;font-size:1.5rem">⬛</div>'
                )

                st.markdown(f"""
                <div style="background:#161B22;border:1px solid #30363D;
                            border-top:3px solid #f08030;border-radius:8px;
                            padding:1.2rem 1.4rem;font-family:'JetBrains Mono',monospace">
                  <div style="font-size:.58rem;color:#8B949E;letter-spacing:.15em;
                              margin-bottom:.5rem">EASY WAY · RETORNO AL ALMACÉN</div>
                  <div style="font-size:1.4rem;font-weight:700;color:#f08030;
                              letter-spacing:2px;margin-bottom:.2rem">
                    {t_activa['Part']}
                  </div>
                  <div style="font-size:.75rem;color:#8B949E;margin-bottom:.8rem">
                    {str(t_activa['Description'])[:50]}
                  </div>
                  <div style="border-top:1px solid #30363D;margin:.6rem 0"></div>
                  <div style="display:flex;gap:1rem;align-items:flex-start">
                    <div style="flex:1">
                      <div style="font-size:.62rem;color:#8B949E">Yardaje retorno</div>
                      <div style="font-size:1.15rem;font-weight:700;color:#2ec27e">
                        {yd_activo:.2f} YD
                      </div>
                      <div style="margin-top:.6rem;font-size:.7rem;color:#8B949E">
                        {fecha_now} · {hora_now}
                      </div>
                      <div style="margin-top:.3rem;font-size:.62rem;color:#484f58">
                        QR: {payload}
                      </div>
                    </div>
                    <div style="text-align:center">
                      {qr_html}
                      <div style="font-size:.58rem;color:#8B949E;margin-top:3px">
                        Escanea para verificar
                      </div>
                    </div>
                  </div>
                </div>
                """, unsafe_allow_html=True)

                with st.expander("Renderizado Labelary"):
                    enc = urllib.parse.quote(zpl_activo)
                    url = f"https://api.labelary.com/v1/printers/8dpmm/labels/4x1.5/0/{enc}"
                    try:
                        st.image(url, use_column_width=True)
                    except Exception:
                        st.caption("Sin conexión a Labelary.")

                with st.expander("Ver ZPL"):
                    st.code(zpl_activo, language="text")

                st.markdown("---")

                # ── Botones de acción ────────────────────────────────────
                ac1, ac2 = st.columns(2)

                with ac1:
                    ya_impreso = st.session_state["_yd_impreso"]
                    btn_txt = "🖨️  Reimprimir" if ya_impreso else "🖨️  Imprimir y actualizar stock"
                    if st.button(btn_txt, type="primary",
                                 use_container_width=True, key="btn_imprimir_yd"):
                        ok, msg = _send_to_printer(zpl_activo, ip, int(port))
                        if ok:
                            oh_anterior = float(t_activa["On Hand"])
                            if _actualizar_on_hand(t_activa["Part"], yd_activo):
                                st.session_state["_yd_impreso"] = True
                                st.session_state["_yd_historial"].append({
                                    "fecha":       fecha_now,
                                    "hora":        hora_now,
                                    "usuario":     user.username,
                                    "part":        t_activa["Part"],
                                    "descripcion": str(t_activa["Description"])[:50],
                                    "oh_anterior": oh_anterior,
                                    "oh_nuevo":    yd_activo,
                                    "diferencia":  round(yd_activo - oh_anterior, 2),
                                })
                                st.success(
                                    f"Impreso - Stock actualizado: "
                                    f"**{oh_anterior:.2f} → {yd_activo:.2f} YD**"
                                )
                            else:
                                st.warning("Impresión OK pero no se pudo actualizar el Excel.")
                        else:
                            st.error(msg)

                with ac2:
                    st.download_button(
                        "⬇️  Descargar ZPL",
                        data=zpl_activo.encode("utf-8"),
                        file_name=f"retorno_{t_activa['Part']}_{datetime.now().strftime('%Y%m%d_%H%M')}.zpl",
                        mime="text/plain",
                        use_container_width=True,
                        key="dl_yd_zpl",
                    )

    # ════════════════════════════════════════════════════════════════════
    # TAB 2 — Historial de retornos
    # ════════════════════════════════════════════════════════════════════
    with tab_historial:
        st.markdown("#### Retornos registrados en esta sesión")
        historial = st.session_state["_yd_historial"]

        if not historial:
            st.info("Aún no hay retornos en esta sesión.")
            return

        df_h = pd.DataFrame(historial)

        hm1, hm2, hm3 = st.columns(3)
        with hm1:
            st.markdown(_metric("Retornos", str(len(df_h))), unsafe_allow_html=True)
        with hm2:
            total_diff = df_h["diferencia"].sum()
            col = "#e05555" if total_diff < 0 else "#2ec27e"
            st.markdown(_metric("Δ Yardas total", f"{total_diff:+.2f}", col),
                        unsafe_allow_html=True)
        with hm3:
            st.markdown(_metric("Partes únicas", str(df_h["part"].nunique())),
                        unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)
        st.dataframe(df_h, use_container_width=True, hide_index=True)

        csv = io.StringIO()
        df_h.to_csv(csv, index=False)
        st.download_button(
            "⬇️  Exportar historial CSV",
            data=csv.getvalue().encode("utf-8"),
            file_name=f"retornos_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
            key="dl_hist_yd",
        )
