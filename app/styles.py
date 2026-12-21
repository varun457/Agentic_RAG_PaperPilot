"""Design system and theme stylesheets for PaperPilot."""

DARK_TOKENS = {
    "bg_primary": "#0F1115",
    "bg_secondary": "#161920",
    "bg_elevated": "#1C2029",
    "bg_hover": "#232834",
    "bg_user_msg": "#1E232E",
    "bg_composer": "#171A22",
    "border_subtle": "rgba(255, 255, 255, 0.08)",
    "border_medium": "rgba(255, 255, 255, 0.14)",
    "border_focus": "rgba(99, 132, 255, 0.55)",
    "text_primary": "#F3F4F6",
    "text_secondary": "#9CA3AF",
    "text_muted": "#6B7280",
    "accent": "#6384FF",
    "accent_soft": "rgba(99, 132, 255, 0.14)",
    "accent_text": "#93ADFF",
    "success": "#34D399",
    "success_soft": "rgba(52, 211, 153, 0.12)",
    "warning": "#FBBF24",
    "danger": "#F87171",
    "shadow_sm": "0 1px 2px rgba(0, 0, 0, 0.25)",
    "shadow_composer": "0 8px 30px rgba(0, 0, 0, 0.35)",
    "code_bg": "#12151C",
}

LIGHT_TOKENS = {
    "bg_primary": "#FFFFFF",
    "bg_secondary": "#F8F9FB",
    "bg_elevated": "#F1F3F7",
    "bg_hover": "#EAECEF",
    "bg_user_msg": "#F3F4F6",
    "bg_composer": "#FFFFFF",
    "border_subtle": "rgba(15, 23, 42, 0.08)",
    "border_medium": "rgba(15, 23, 42, 0.15)",
    "border_focus": "rgba(59, 91, 219, 0.45)",
    "text_primary": "#111827",
    "text_secondary": "#4B5563",
    "text_muted": "#9CA3AF",
    "accent": "#3B5BDB",
    "accent_soft": "rgba(59, 91, 219, 0.09)",
    "accent_text": "#3B5BDB",
    "success": "#059669",
    "success_soft": "rgba(5, 150, 105, 0.1)",
    "warning": "#D97706",
    "danger": "#DC2626",
    "shadow_sm": "0 1px 2px rgba(15, 23, 42, 0.05)",
    "shadow_composer": "0 8px 28px rgba(15, 23, 42, 0.08)",
    "code_bg": "#F6F8FA",
}


def build_css(theme: str = "dark") -> str:
    """Return the complete CSS stylesheet for the selected theme ('dark' or 'light')."""
    t = LIGHT_TOKENS if theme == "light" else DARK_TOKENS

    return f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@20..48,100..700,0..1,-50..200&display=swap');

:root {{
    --pp-bg-primary: {t['bg_primary']};
    --pp-bg-secondary: {t['bg_secondary']};
    --pp-bg-elevated: {t['bg_elevated']};
    --pp-bg-hover: {t['bg_hover']};
    --pp-bg-user-msg: {t['bg_user_msg']};
    --pp-bg-composer: {t['bg_composer']};
    --pp-border-subtle: {t['border_subtle']};
    --pp-border-medium: {t['border_medium']};
    --pp-border-focus: {t['border_focus']};
    --pp-text-primary: {t['text_primary']};
    --pp-text-secondary: {t['text_secondary']};
    --pp-text-muted: {t['text_muted']};
    --pp-accent: {t['accent']};
    --pp-accent-soft: {t['accent_soft']};
    --pp-accent-text: {t['accent_text']};
    --pp-success: {t['success']};
    --pp-success-soft: {t['success_soft']};
    --pp-warning: {t['warning']};
    --pp-danger: {t['danger']};
    --pp-shadow-sm: {t['shadow_sm']};
    --pp-shadow-composer: {t['shadow_composer']};
    --pp-code-bg: {t['code_bg']};
    --pp-font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    --pp-font-mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
}}

/* ---- Base App & Typography ---- */
html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
    background-color: var(--pp-bg-primary) !important;
    color: var(--pp-text-primary) !important;
    font-family: var(--pp-font-sans) !important;
    -webkit-font-smoothing: antialiased;
}}

/* Ensure popovers, dialogs, and dropdown menus follow theme tokens */
[data-testid="stPopoverBody"],
div[role="dialog"],
[data-baseweb="popover"] > div,
[data-baseweb="menu"] {{
    background-color: var(--pp-bg-secondary) !important;
    color: var(--pp-text-primary) !important;
    border-color: var(--pp-border-medium) !important;
}}

[data-baseweb="menu"] li,
[data-testid="stRadio"] label,
[data-testid="stRadio"] p {{
    color: var(--pp-text-primary) !important;
}}

/* Apply sans font to text elements WITHOUT overriding Material Symbols icon spans */
.stApp p,
.stApp li,
.stApp h1,
.stApp h2,
.stApp h3,
.stApp h4,
.stApp h5,
.stApp h6,
.stApp input,
.stApp textarea,
.stApp select,
.stApp button,
.stApp label {{
    font-family: var(--pp-font-sans);
}}

/* Explicitly preserve Streamlit's Material Symbols icon font */
[data-testid="stIconMaterial"],
.material-symbols-rounded,
.material-symbols-outlined {{
    font-family: "Material Symbols Rounded", "Material Symbols Outlined", sans-serif !important;
    font-weight: normal !important;
    font-style: normal !important;
    line-height: 1 !important;
    letter-spacing: normal !important;
    text-transform: none !important;
    white-space: nowrap !important;
}}

.stApp code, .stApp pre {{
    font-family: var(--pp-font-mono) !important;
}}

/* Hide Streamlit Deploy & MainMenu ONLY; keep sidebar collapse/expand controls accessible */
#MainMenu {{ visibility: hidden; }}
[data-testid="stMainMenu"],
[data-testid="stAppDeployButton"],
.stAppDeployButton,
footer {{
    display: none !important;
}}
header[data-testid="stHeader"] {{
    background: transparent !important;
    backdrop-filter: none !important;
    height: 2.5rem !important;
}}
[data-testid="stExpandSidebarButton"],
[data-testid="stSidebarCollapseButton"] {{
    visibility: visible !important;
    opacity: 1 !important;
    color: var(--pp-text-secondary) !important;
}}
[data-testid="stExpandSidebarButton"]:hover,
[data-testid="stSidebarCollapseButton"]:hover {{
    color: var(--pp-text-primary) !important;
    background: var(--pp-bg-hover) !important;
    border-radius: 8px !important;
}}

/* Constrain main chat column for comfortable reading (Claude/ChatGPT style) */
.block-container,
[data-testid="stMainBlockContainer"] {{
    max-width: 760px !important;
    padding-top: 0.75rem !important;
    padding-bottom: 0.75rem !important;
    margin: 0 auto !important;
    min-height: calc(100vh - 2.5rem) !important;
    display: flex !important;
    flex-direction: column !important;
    overflow: visible !important;
}}

[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {{
    flex: 1 0 auto !important;
    display: flex !important;
    flex-direction: column !important;
    overflow: visible !important;
}}

/* ---- Sidebar ---- */
[data-testid="stSidebar"] {{
    background-color: var(--pp-bg-secondary) !important;
    border-right: 1px solid var(--pp-border-subtle) !important;
}}

[data-testid="stSidebar"][aria-expanded="true"] {{
    width: 270px !important;
    min-width: 270px !important;
    max-width: 270px !important;
}}

[data-testid="stSidebar"] .block-container {{
    padding-top: 0.75rem !important;
    padding-left: 0.75rem !important;
    padding-right: 0.75rem !important;
    max-width: 100% !important;
}}

.pp-brand {{
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 2px 2px 8px;
}}

.pp-brand-icon {{
    width: 28px;
    height: 28px;
    border-radius: 8px;
    overflow: hidden;
    border: 1px solid var(--pp-border-medium);
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}}

.pp-brand-icon img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
}}

.pp-brand-name {{
    font-size: 0.95rem;
    font-weight: 600;
    letter-spacing: -0.02em;
    color: var(--pp-text-primary);
    line-height: 1.2;
}}

.pp-brand-tag {{
    font-size: 0.7rem;
    color: var(--pp-text-muted);
    letter-spacing: 0.01em;
}}

.pp-sidebar-group {{
    font-size: 0.68rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--pp-text-muted);
    margin: 10px 4px 4px;
}}

/* Sidebar buttons: compact, subtle ghost style */
[data-testid="stSidebar"] .stButton > button {{
    border-radius: 7px !important;
    font-size: 0.8rem !important;
    font-weight: 500 !important;
    min-height: 30px !important;
    padding: 0.2rem 0.6rem !important;
    transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease !important;
    box-shadow: none !important;
}}

[data-testid="stSidebar"] [data-testid="stTextInput"] > div,
[data-testid="stSidebar"] [data-testid="stTextInput"] > div > div,
[data-testid="stSidebar"] [data-testid="stTextInput"] input {{
    background-color: var(--pp-bg-elevated) !important;
    color: var(--pp-text-primary) !important;
    border-color: var(--pp-border-subtle) !important;
    min-height: 32px !important;
    font-size: 0.8rem !important;
}}

[data-testid="stSidebar"] [data-testid="stTextInput"] input {{
    padding: 0.25rem 0.6rem !important;
}}

[data-testid="stSidebar"] [data-testid="stTextInput"] input::placeholder {{
    color: var(--pp-text-muted) !important;
    opacity: 1 !important;
}}

[data-testid="stSidebar"] .stButton > button[kind="secondary"],
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] {{
    background-color: transparent !important;
    border: 1px solid transparent !important;
    color: var(--pp-text-secondary) !important;
    text-align: left !important;
    justify-content: flex-start !important;
}}

[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover,
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover {{
    background-color: var(--pp-bg-hover) !important;
    color: var(--pp-text-primary) !important;
}}

[data-testid="stSidebar"] .stButton > button[kind="primary"],
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] {{
    background-color: var(--pp-accent) !important;
    border: 1px solid var(--pp-accent) !important;
    color: #FFFFFF !important;
}}

/* Active conversation highlight */
[class*="st-key-pp_conv_active_"] [data-testid="stButton"] > button {{
    background-color: var(--pp-bg-elevated) !important;
    color: var(--pp-text-primary) !important;
    border: 1px solid var(--pp-border-subtle) !important;
    font-weight: 600 !important;
}}

/* Compact conversation '⋯' menu button */
[class*="st-key-pp_conv_menu_"] button {{
    padding: 0.1rem 0.2rem !important;
    min-height: 28px !important;
    justify-content: center !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    color: var(--pp-text-muted) !important;
}}

[class*="st-key-pp_conv_menu_"] button:hover {{
    background: var(--pp-bg-hover) !important;
    color: var(--pp-text-primary) !important;
}}

/* Document row in sidebar */
.pp-doc-item {{
    background: var(--pp-bg-elevated);
    border: 1px solid var(--pp-border-subtle);
    border-radius: 8px;
    padding: 8px 10px;
    margin-bottom: 6px;
}}

.pp-doc-name {{
    font-size: 0.8rem;
    font-weight: 500;
    color: var(--pp-text-primary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}}

.pp-doc-meta {{
    font-size: 0.7rem;
    color: var(--pp-text-muted);
    margin-top: 2px;
}}

/* Sidebar footer profile & status */
.pp-status-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 0.74rem;
    font-weight: 500;
    padding: 4px 10px;
    border-radius: 999px;
    background: var(--pp-bg-elevated);
    border: 1px solid var(--pp-border-subtle);
    color: var(--pp-text-secondary);
}}

.pp-dot-online {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--pp-success);
    display: inline-block;
}}

.pp-dot-offline {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--pp-danger);
    display: inline-block;
}}

.pp-profile-row {{
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 6px;
    border-radius: 8px;
    margin-top: 6px;
}}

.pp-avatar {{
    width: 26px;
    height: 26px;
    border-radius: 50%;
    overflow: hidden;
    border: 1px solid var(--pp-border-subtle);
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}}

.pp-avatar img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center 42%;
    transform: scale(1.18);
    display: block;
}}

/* ---- Main Chat Header ---- */
.pp-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 2px 0 8px;
    margin-bottom: 8px;
    border-bottom: 1px solid var(--pp-border-subtle);
}}

.pp-header-left {{
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 0;
}}

.pp-header-title {{
    font-size: 0.92rem;
    font-weight: 600;
    color: var(--pp-text-primary);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}}

.pp-header-badges {{
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
}}

.pp-badge {{
    font-size: 0.7rem;
    font-weight: 500;
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--pp-bg-elevated);
    border: 1px solid var(--pp-border-subtle);
    color: var(--pp-text-secondary);
    white-space: nowrap;
}}

.pp-badge-accent {{
    background: var(--pp-accent-soft);
    border-color: transparent;
    color: var(--pp-accent-text);
}}

/* ---- Empty State ---- */
.pp-empty {{
    text-align: center;
    padding: 20px 16px 14px;
    max-width: 540px;
    margin: 0 auto;
}}

.pp-empty-mark {{
    width: 34px;
    height: 34px;
    margin: 0 auto 10px;
    border-radius: 9px;
    overflow: hidden;
    border: 1px solid var(--pp-border-medium);
    display: flex;
    align-items: center;
    justify-content: center;
}}

.pp-empty-mark img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
}}

.pp-empty h1 {{
    font-size: 1.2rem;
    font-weight: 600;
    letter-spacing: -0.02em;
    color: var(--pp-text-primary);
    margin: 0 0 5px;
}}

.pp-empty p {{
    font-size: 0.84rem;
    color: var(--pp-text-secondary);
    line-height: 1.45;
    margin: 0;
}}

/* ---- Conversation Messages & Avatars ---- */
[data-testid="stChatMessage"] {{
    background: transparent !important;
    border: none !important;
    padding: 0.35rem 0 !important;
    gap: 0.65rem !important;
}}

[data-testid="stChatMessageAvatarUser"],
[data-testid="stChatMessageAvatarAssistant"] {{
    width: 26px !important;
    height: 26px !important;
    min-width: 26px !important;
    border-radius: 50% !important;
    overflow: hidden !important;
    border: 1px solid var(--pp-border-subtle) !important;
    background: transparent !important;
}}

[data-testid="stChatMessageAvatarUser"] img {{
    width: 100% !important;
    height: 100% !important;
    object-fit: cover !important;
    object-position: center 42% !important;
    transform: scale(1.18) !important;
}}

[data-testid="stChatMessageAvatarAssistant"] img {{
    width: 100% !important;
    height: 100% !important;
    object-fit: cover !important;
}}

.pp-user-bubble {{
    background: var(--pp-bg-user-msg);
    border: 1px solid var(--pp-border-subtle);
    border-radius: 12px;
    padding: 7px 12px;
    color: var(--pp-text-primary);
    font-size: 0.875rem;
    line-height: 1.5;
    white-space: pre-wrap;
    word-break: break-word;
}}

/* Assistant editorial typography */
[data-testid="stChatMessageContent"] {{
    color: var(--pp-text-primary);
    font-size: 0.885rem;
    line-height: 1.58;
}}

[data-testid="stChatMessageContent"] h1,
[data-testid="stChatMessageContent"] h2,
[data-testid="stChatMessageContent"] h3 {{
    letter-spacing: -0.015em;
    font-weight: 600;
    font-size: 0.94rem;
    margin-top: 0.8em;
    margin-bottom: 0.3em;
}}

[data-testid="stChatMessageContent"] pre {{
    background: var(--pp-code-bg) !important;
    border: 1px solid var(--pp-border-subtle) !important;
    border-radius: 8px !important;
}}

.pp-msg-footer {{
    display: flex;
    align-items: center;
    gap: 8px;
    margin-top: 3px;
    margin-bottom: 2px;
    font-size: 0.7rem;
    color: var(--pp-text-muted);
}}

/* Subtle action buttons beneath assistant responses */
[class*="st-key-pp_action_row_"] {{
    margin-top: 2px;
}}

[class*="st-key-pp_action_row_"] .stButton > button,
[class*="st-key-pp_action_row_"] [data-testid="stBaseButton-secondary"] {{
    background-color: transparent !important;
    background: transparent !important;
    border: 1px solid var(--pp-border-subtle) !important;
    color: var(--pp-text-secondary) !important;
    padding: 1px 8px !important;
    min-height: 26px !important;
    font-size: 0.73rem !important;
    font-weight: 500 !important;
    border-radius: 6px !important;
    white-space: nowrap !important;
}}

[class*="st-key-pp_action_row_"] .stButton > button:hover,
[class*="st-key-pp_action_row_"] [data-testid="stBaseButton-secondary"]:hover {{
    background-color: var(--pp-bg-hover) !important;
    background: var(--pp-bg-hover) !important;
    border-color: var(--pp-border-medium) !important;
    color: var(--pp-text-primary) !important;
}}

/* ---- Sources & Citation Audit ---- */
.pp-source-card {{
    background: var(--pp-bg-secondary);
    border: 1px solid var(--pp-border-subtle);
    border-radius: 8px;
    padding: 10px 12px;
    margin-bottom: 8px;
}}

.pp-source-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    font-size: 0.8rem;
    font-weight: 600;
    color: var(--pp-text-primary);
    margin-bottom: 4px;
}}

.pp-source-score {{
    font-size: 0.72rem;
    font-weight: 500;
    color: var(--pp-accent-text);
    background: var(--pp-accent-soft);
    padding: 1px 7px;
    border-radius: 999px;
}}

.pp-source-snippet {{
    font-size: 0.8rem;
    line-height: 1.5;
    color: var(--pp-text-secondary);
}}

/* ---- Agent Activity Timeline ---- */
.pp-activity-step {{
    display: flex;
    align-items: flex-start;
    gap: 8px;
    padding: 4px 0;
    font-size: 0.83rem;
    color: var(--pp-text-secondary);
}}

.pp-activity-dot {{
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: var(--pp-accent);
    margin-top: 7px;
    flex-shrink: 0;
}}

/* ---- Unified Fixed Bottom Composer ---- */
.st-key-pp_chat_area {{
    padding-bottom: 170px !important;
}}

.st-key-pp_unified_composer {{
    position: fixed !important;
    bottom: 0.75rem !important;
    left: 0 !important;
    right: 0 !important;
    margin: 0 auto !important;
    width: min(730px, calc(100vw - 32px)) !important;
    z-index: 99 !important;
    background: var(--pp-bg-composer) !important;
    border: 1px solid var(--pp-border-medium) !important;
    border-radius: 14px !important;
    padding: 8px 12px 8px !important;
    box-shadow: 0 22px 0 18px var(--pp-bg-primary), var(--pp-shadow-composer) !important;
    transition: left 0.2s ease, width 0.2s ease, border-color 0.15s ease !important;
}}

@media (min-width: 769px) {{
    .stApp:has([data-testid="stSidebar"]:not([aria-expanded="false"])) .st-key-pp_unified_composer {{
        left: 270px !important;
        width: min(730px, calc(100vw - 302px)) !important;
    }}
}}

.st-key-pp_unified_composer:focus-within {{
    border-color: var(--pp-border-focus) !important;
}}

/* Borderless multiline input inside unified composer */
.st-key-pp_unified_composer [data-testid="stTextArea"] textarea {{
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    padding: 4px 2px !important;
    font-size: 0.875rem !important;
    line-height: 1.45 !important;
    color: var(--pp-text-primary) !important;
    caret-color: var(--pp-text-primary) !important;
    resize: none !important;
    min-height: 44px !important;
}}

.st-key-pp_unified_composer [data-testid="stTextArea"] textarea::placeholder {{
    color: var(--pp-text-muted) !important;
    opacity: 1 !important;
}}

.st-key-pp_unified_composer [data-testid="stTextArea"] > div,
.st-key-pp_unified_composer [data-testid="stTextArea"] > div > div {{
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
}}

.pp-composer-divider {{
    border-top: 1px solid var(--pp-border-subtle);
    margin: 6px 0 6px;
}}

/* Compact toolbar controls inside unified composer */
.st-key-pp_composer_toolbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
}}

.st-key-pp_unified_composer [data-testid="stButton"] > button,
.st-key-pp_unified_composer [data-testid="stPopover"] > div > button {{
    background: var(--pp-bg-elevated) !important;
    border: 1px solid var(--pp-border-subtle) !important;
    border-radius: 999px !important;
    color: var(--pp-text-secondary) !important;
    font-size: 0.78rem !important;
    font-weight: 500 !important;
    min-height: 30px !important;
    height: 30px !important;
    padding: 0 11px !important;
    white-space: nowrap !important;
}}

.st-key-pp_unified_composer [data-testid="stButton"] > button:hover,
.st-key-pp_unified_composer [data-testid="stPopover"] > div > button:hover {{
    background: var(--pp-bg-hover) !important;
    border-color: var(--pp-border-medium) !important;
    color: var(--pp-text-primary) !important;
}}

/* Primary Send ↑ button at far right */
.st-key-pp_composer_send button {{
    background: var(--pp-accent) !important;
    border: 1px solid var(--pp-accent) !important;
    color: #FFFFFF !important;
    border-radius: 8px !important;
    min-width: 32px !important;
    width: 32px !important;
    height: 30px !important;
    min-height: 30px !important;
    padding: 0 !important;
    font-weight: 600 !important;
}}

.st-key-pp_composer_send button:hover {{
    filter: brightness(1.08);
}}

/* Starter prompt pills */
.st-key-pp_starter_list {{
    max-width: 540px;
    margin: 0 auto 0.5rem auto;
}}

.st-key-pp_starter_list .stButton > button {{
    background: var(--pp-bg-secondary) !important;
    border: 1px solid var(--pp-border-subtle) !important;
    border-radius: 9px !important;
    color: var(--pp-text-secondary) !important;
    font-size: 0.8rem !important;
    font-weight: 450 !important;
    min-height: 32px !important;
    padding: 0.35rem 0.75rem !important;
    text-align: left !important;
    justify-content: flex-start !important;
}}

.st-key-pp_starter_list .stButton > button:hover {{
    background: var(--pp-bg-hover) !important;
    border-color: var(--pp-border-medium) !important;
    color: var(--pp-text-primary) !important;
}}

.pp-doc-chips {{
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin: 2px 0 4px;
}}

.pp-chip {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: 0.72rem;
    font-weight: 500;
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--pp-bg-elevated);
    border: 1px solid var(--pp-border-subtle);
    color: var(--pp-text-secondary);
}}

/* Style chat_input inside bottom container */
[data-testid="stChatInput"] {{
    background: var(--pp-bg-composer) !important;
    border: 1px solid var(--pp-border-medium) !important;
    border-radius: 14px !important;
    box-shadow: var(--pp-shadow-sm) !important;
}}

[data-testid="stChatInput"]:focus-within {{
    border-color: var(--pp-border-focus) !important;
}}

/* Expander & Status widgets */
div[data-testid="stStatusWidget"],
div[data-testid="stExpander"],
div[data-testid="stExpander"] details,
div[data-testid="stExpander"] summary {{
    background-color: var(--pp-bg-secondary) !important;
    color: var(--pp-text-primary) !important;
    border-color: var(--pp-border-subtle) !important;
    border-radius: 10px !important;
}}

/* Responsive adjustments */
@media (max-width: 768px) {{
    .block-container {{
        padding-left: 0.75rem !important;
        padding-right: 0.75rem !important;
    }}
    .pp-header {{
        flex-direction: column;
        align-items: flex-start;
        gap: 6px;
    }}
    .pp-empty h1 {{
        font-size: 1.35rem;
    }}
}}
</style>
"""
