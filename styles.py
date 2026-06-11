APP_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;700&display=swap');

:root {
  --bg: #061426;
  --panel: #0f2338;
  --panel-soft: #132b45;
  --panel-strong: #183653;
  --ink: #edf5ff;
  --muted: #9fb1c8;
  --line: #25435f;
  --nav: #08213b;
  --nav-dark: #020b16;
  --accent: #3b82f6;
  --accent-strong: #1d4ed8;
  --blue: #3b82f6;
  --green: #2dd4bf;
  --orange: #f59e0b;
  --rose: #fb7185;
  --slate-blue: #8aa2be;
  --danger: #ef4444;
  --warning: #f59e0b;
  --label-paper: #f8fafc;
  --label-ink: #071d3a;
  --shadow: 0 14px 30px rgba(0, 0, 0, .28);
  --shadow-soft: 0 8px 18px rgba(0, 0, 0, .18);
}

html, body, [class*="css"], .stApp {
  font-family: Inter, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif !important;
}

.stApp,
.block-container,
section.main,
header[data-testid="stHeader"],
html,
body,
[data-testid="stAppViewContainer"],
[data-testid="stMain"],
[data-testid="stVerticalBlock"],
.main {
  background: #08213b !important;
}

.block-container {
  max-width: 1320px;
  padding-top: .85rem !important;
  padding-bottom: 1.6rem !important;
  padding-left: 1rem !important;
  padding-right: 1rem !important;
}

[data-testid="stSidebar"] {
  background: #061426 !important;
  border-right: 1px solid #25435f;
}

[data-testid="stSidebar"] [data-testid="stSidebarContent"] {
  background: #061426 !important;
  padding: .85rem .8rem;
}

[data-testid="stSidebar"] img {
  border-radius: 8px;
}

.sidebar-module-preview {
  background: #0f2338;
  border: 1px solid #25435f;
  border-radius: 8px;
  padding: .7rem;
  margin-top: .7rem;
  text-align: center;
  box-shadow: var(--shadow-soft);
}

.sidebar-module-title {
  color: var(--ink);
  font-size: .86rem;
  font-weight: 800;
  margin-top: .4rem;
}

.sidebar-module-status {
  color: var(--muted);
  font-size: .72rem;
  margin-top: .15rem;
}

.app-header {
  background: #0d2238;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: .65rem .85rem;
  margin-bottom: .7rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1.5rem;
  box-shadow: var(--shadow-soft);
}

.app-header::before {
  content: none;
}

.header-logo {
  object-fit: contain;
  display: block;
  flex: 0 0 auto;
}

.primary-logo {
  width: 128px;
  height: 48px;
  filter: brightness(0) invert(1);
}

.secondary-logo {
  width: 76px;
  height: 42px;
  border-radius: 7px;
}

.active-module-icon {
  width: 42px;
  height: 42px;
  object-fit: contain;
  background: #132b45;
  border: 1px solid #294b6d;
  border-radius: 8px;
  padding: .38rem;
  flex: 0 0 auto;
}

.header-copy {
  flex: 1 1 auto;
  text-align: left;
  min-width: 260px;
}

.brand-title {
  color: var(--ink);
  font-size: 1.32rem;
  font-weight: 800;
  letter-spacing: 0;
  margin: 0;
}

.brand-subtitle {
  color: var(--muted);
  font-size: .84rem;
  margin: .18rem 0 0;
}

.user-chip {
  display: inline-flex;
  align-items: center;
  gap: .45rem;
  background: #0a1a2d;
  border: 1px solid #294b6d;
  border-radius: 999px;
  padding: .28rem .72rem;
  font-size: .76rem;
  font-weight: 700;
  color: var(--ink);
}

.role-sup { color: var(--green) !important; }
.role-oper { color: var(--accent) !important; }

.access-denied {
  background: rgba(239, 68, 68, .12);
  border: 1px solid rgba(239, 68, 68, .35);
  border-radius: 8px;
  padding: 1.1rem 1.3rem;
  margin: .6rem 0;
  color: var(--danger) !important;
}

.module-switch-title {
  color: var(--ink);
  font-weight: 800;
  font-size: .72rem;
  letter-spacing: .12em;
  text-transform: uppercase;
  margin: .1rem 0 .8rem;
  padding: 0;
}

.module-panel {
  background: #061426;
  border: 1px solid #25435f;
  border-radius: 8px;
  padding: .95rem;
  box-shadow: var(--shadow-soft);
  position: sticky;
  top: .75rem;
}

.module-card {
  min-height: 82px;
  background: #0f2338;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: .75rem;
  display: flex;
  align-items: center;
  gap: .75rem;
  box-shadow: var(--shadow-soft);
  position: relative;
  overflow: hidden;
  margin-bottom: .5rem;
}

.module-card.active {
  border-color: #62a2ff;
  background: #0b4f9f;
  box-shadow: var(--shadow);
}

.module-card::before {
  content: "";
  width: 5px;
  align-self: stretch;
  border-radius: 999px;
  background: var(--accent);
}

.module-card img {
  width: 44px;
  height: 44px;
  object-fit: contain;
  background: rgba(255, 255, 255, .08);
  border: 1px solid rgba(255, 255, 255, .18);
  border-radius: 8px;
  padding: .5rem;
}

.module-labels::before { background: var(--green); }
.module-warehouse::before { background: var(--orange); }
.module-yardage::before { background: var(--rose); }
.module-users::before { background: var(--accent); }

.module-card-title {
  color: var(--ink);
  font-size: .9rem;
  font-weight: 800;
  line-height: 1.15;
}

.module-card-status {
  color: var(--muted);
  font-size: .74rem;
  margin-top: .3rem;
  font-weight: 600;
}

.placeholder-panel,
.section-panel,
.wh-hero,
.wh-card,
.print-strip {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 8px;
  box-shadow: var(--shadow-soft);
}

.placeholder-panel {
  padding: 1.15rem;
  margin-top: 1.1rem;
  display: flex;
  align-items: center;
  gap: 1.25rem;
}

.placeholder-panel img {
  width: 96px;
  height: 96px;
  object-fit: contain;
}

.placeholder-panel h2 {
  margin: 0 0 .35rem;
}

.placeholder-panel p,
.print-strip span {
  margin: 0;
  color: var(--muted) !important;
}

.print-strip {
  display: flex;
  align-items: center;
  gap: .8rem;
  padding: .85rem;
  margin-bottom: .9rem;
}

.print-strip img {
  width: 44px;
  height: 44px;
  object-fit: contain;
}

.print-strip strong,
.print-strip span {
  display: block;
}

.print-strip span {
  font-size: .85rem;
  margin-top: .12rem;
}

.section-panel {
  padding: 1.1rem;
}

.preview-label {
  background: var(--label-paper);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 1.2rem;
  min-height: 330px;
  display: grid;
  grid-template-columns: 1fr 170px;
  gap: 1.1rem;
  color: var(--label-ink);
  box-shadow: var(--shadow-soft);
}

.preview-kicker,
.preview-label-text {
  font-size: .72rem;
  font-weight: 800;
  letter-spacing: .08em;
  color: var(--muted);
  text-transform: uppercase;
}

.preview-material {
  font-size: 1.45rem;
  line-height: 1.12;
  font-weight: 800;
  margin: .55rem 0 1rem;
  color: var(--label-ink);
  overflow-wrap: anywhere;
}

.preview-row {
  border-top: 1px solid var(--line);
  padding-top: .72rem;
  margin-top: .72rem;
}

.preview-value {
  font-size: 1.35rem;
  font-weight: 800;
  color: var(--label-ink);
  overflow-wrap: anywhere;
}

.qr-panel {
  align-self: start;
  background: #f8fafc;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: .55rem;
}

.qr-image {
  width: 100%;
  aspect-ratio: 1;
  display: block;
  image-rendering: pixelated;
}

.qr-status {
  margin-top: .45rem;
  color: var(--green);
  font-size: .72rem;
  font-weight: 800;
  text-align: center;
  text-transform: uppercase;
}

.qr-payload {
  grid-column: 1 / -1;
  font-family: "JetBrains Mono", monospace;
  font-size: .82rem;
  color: var(--muted);
  background: #f8fafc;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: .65rem;
  overflow-wrap: anywhere;
}

.zpl-box {
  background: #111827;
  color: #b7f7cb;
  border-radius: 8px;
  padding: 1rem;
  font-family: "JetBrains Mono", monospace;
  font-size: .78rem;
  line-height: 1.55;
  white-space: pre-wrap;
  overflow-x: auto;
}

.wh-hero {
  padding: .95rem 1.05rem;
  margin: .25rem 0 .8rem;
  background: #0f2338;
  border-color: #315f91;
}

.wh-hero-title {
  font-size: 1.22rem;
  font-weight: 800;
  color: var(--ink);
  margin: 0;
}

.wh-hero-copy {
  color: var(--muted);
  margin: .25rem 0 0;
  font-size: .82rem;
}

.wh-card {
  padding: .8rem;
  margin-bottom: .72rem;
}

.wh-card-title {
  color: var(--ink);
  font-size: .92rem;
  font-weight: 800;
  margin-bottom: .65rem;
}

.ew-metric {
  background: #0f2338;
  border: 1px solid #294b6d;
  border-radius: 8px;
  padding: .75rem;
  box-shadow: var(--shadow-soft);
  min-height: 88px;
}

.ew-metric-title {
  color: var(--muted);
  font-size: .68rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: .06em;
}

.ew-metric-value {
  color: var(--ink);
  font-size: 1.22rem;
  font-weight: 800;
  margin-top: .25rem;
}

.ew-metric-subtitle {
  color: var(--muted);
  font-size: .68rem;
  margin-top: .22rem;
}

.health-row {
  display: grid;
  grid-template-columns: 104px 1fr 64px;
  align-items: center;
  gap: .65rem;
  margin: .36rem 0;
  font-size: .76rem;
}

.health-track {
  height: 9px;
  border-radius: 999px;
  background: #071a2e;
  overflow: hidden;
}

.health-fill {
  height: 100%;
  border-radius: 999px;
}

[data-testid="stFileUploader"] {
  background: var(--panel);
  border: 1.5px dashed #406488;
  border-radius: 8px;
}

[data-testid="stFileUploader"] * {
  color: var(--muted) !important;
}

.stTabs [data-baseweb="tab-list"] {
  background: #0d2137;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: .25rem;
  box-shadow: var(--shadow-soft);
}

.stTabs [data-baseweb="tab"] {
  border-radius: 6px;
  color: var(--muted);
  font-weight: 800;
}

.stTabs [aria-selected="true"] {
  background: #0b4f9f;
  color: #ffffff;
  box-shadow: inset 0 -3px 0 var(--accent);
}

.stRadio [role="radiogroup"] {
  display: grid;
  gap: .45rem;
}

.stRadio [role="radio"] {
  background: #0f2338;
  border: 1px solid #25435f;
  border-radius: 8px;
  padding: .72rem .8rem;
}

.stRadio [aria-checked="true"] {
  background: #0b4f9f;
  border-color: #62a2ff;
}

.stMarkdown,
.stText,
.stCaption,
p,
label,
span,
h1,
h2,
h3,
h4 {
  color: var(--ink) !important;
}

[data-testid="stCaptionContainer"] p {
  color: var(--muted) !important;
}

[data-testid="stMetric"],
[data-testid="stDataFrame"],
.stAlert,
[data-testid="stExpander"],
.stTextInput > div > div,
.stNumberInput > div > div,
.stSelectbox > div > div,
.stMultiSelect > div > div,
.stRadio > div,
textarea {
  background: var(--panel) !important;
  border-color: var(--line) !important;
  border-radius: 8px !important;
}

input,
textarea {
  color: var(--ink) !important;
  background: var(--panel-soft) !important;
}

.stButton > button,
.stDownloadButton > button {
  border-radius: 8px !important;
  min-height: 2.65rem;
  font-weight: 800 !important;
  background: var(--panel) !important;
  border-color: var(--line) !important;
  color: var(--ink) !important;
}

.stButton > button:hover,
.stDownloadButton > button:hover {
  border-color: var(--accent) !important;
  color: var(--accent) !important;
}

.stButton > button[kind="primary"] {
  background: var(--accent) !important;
  border-color: var(--accent-strong) !important;
  color: #ffffff !important;
}

.stButton > button[kind="primary"]:hover {
  background: var(--accent-strong) !important;
  border-color: var(--accent-strong) !important;
  color: #ffffff !important;
}

[data-testid="stMetricValue"] {
  color: var(--ink);
}

@media (max-width: 900px) {
  .app-header {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .primary-logo,
  .secondary-logo {
    width: 120px;
    height: 50px;
  }

  .preview-label {
    grid-template-columns: 1fr;
  }

  .health-row {
    grid-template-columns: 95px 1fr 54px;
  }
}
</style>
"""
