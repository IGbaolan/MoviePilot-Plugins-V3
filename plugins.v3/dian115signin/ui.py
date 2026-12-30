"""签到插件的 Vuetify JSON 界面构件与样式。

MoviePilot V3 的 JSON 渲染模式会直接渲染这里返回的组件字典；本模块不依赖宿主，
便于单元测试。所有样式都使用宿主主题变量，自动适配浅色、深色与透明主题。
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

PAGE_CSS = r"""
.signin-ui {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}
.signin-hero {
  --signin-hero-accent: var(--v-theme-primary);
  --signin-hero-accent-2: var(--v-theme-info);
  position: relative;
  overflow: hidden;
  padding: 22px 24px;
  border-radius: 20px;
  border: 1px solid rgba(var(--signin-hero-accent), .20);
  background:
    radial-gradient(circle at 6% 0%, rgba(var(--signin-hero-accent), .24), transparent 44%),
    linear-gradient(135deg, rgba(var(--signin-hero-accent), .13), rgba(var(--v-theme-surface), .55) 52%, rgba(var(--signin-hero-accent-2), .09));
  box-shadow: 0 16px 36px -26px rgba(var(--signin-hero-accent), .75), inset 0 1px 0 rgba(255, 255, 255, .08);
}
.signin-hero::after {
  content: "";
  position: absolute;
  right: -52px;
  top: -72px;
  width: 190px;
  height: 190px;
  border-radius: 999px;
  background: rgba(var(--signin-hero-accent), .10);
  filter: blur(2px);
  pointer-events: none;
}
.signin-hero--success { --signin-hero-accent: var(--v-theme-success); --signin-hero-accent-2: var(--v-theme-info); }
.signin-hero--already { --signin-hero-accent: var(--v-theme-info); --signin-hero-accent-2: var(--v-theme-primary); }
.signin-hero--failed { --signin-hero-accent: var(--v-theme-error); --signin-hero-accent-2: var(--v-theme-warning); }
.signin-hero--idle { --signin-hero-accent: var(--v-theme-primary); --signin-hero-accent-2: var(--v-theme-info); }
.signin-hero__top {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}
.signin-hero__brand {
  display: flex;
  align-items: flex-start;
  gap: 16px;
  min-width: 0;
  flex: 1 1 320px;
}
.signin-hero__avatar {
  width: 58px;
  height: 58px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 18px;
  color: rgb(var(--signin-hero-accent));
  background: rgba(var(--signin-hero-accent), .14);
  border: 1px solid rgba(var(--signin-hero-accent), .26);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, .14);
}
.signin-hero__copy { min-width: 0; }
.signin-hero__eyebrow {
  color: rgba(var(--v-theme-on-surface), .58);
  font-size: .72rem;
  font-weight: 700;
  letter-spacing: .08em;
  text-transform: uppercase;
  margin-bottom: 4px;
}
.signin-hero__title {
  color: rgba(var(--v-theme-on-surface), .96);
  font-size: 1.45rem;
  font-weight: 760;
  line-height: 1.2;
  letter-spacing: -.01em;
}
.signin-hero__message {
  margin-top: 8px;
  color: rgba(var(--v-theme-on-surface), .70);
  font-size: .84rem;
  line-height: 1.55;
  overflow-wrap: anywhere;
}
.signin-hero__meta {
  position: relative;
  z-index: 1;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 18px;
}
.signin-hero__meta-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: 999px;
  color: rgba(var(--v-theme-on-surface), .68);
  background: rgba(var(--v-theme-surface), .42);
  border: 1px solid rgba(var(--v-theme-on-surface), .08);
  font-size: .72rem;
  line-height: 1.25;
  white-space: nowrap;
}
.signin-stat {
  --signin-stat-color: var(--v-theme-primary);
  position: relative;
  height: 100%;
  min-width: 0;
  overflow: hidden;
  padding: 15px 16px 14px 18px;
  border-radius: 16px;
  border: 1px solid rgba(var(--v-theme-on-surface), .08);
  background: linear-gradient(135deg, rgba(var(--signin-stat-color), .11), rgba(var(--v-theme-surface), .30) 72%);
}
.signin-stat::before {
  content: "";
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 3px;
  background: rgb(var(--signin-stat-color));
  opacity: .9;
}
.signin-stat--primary { --signin-stat-color: var(--v-theme-primary); }
.signin-stat--success { --signin-stat-color: var(--v-theme-success); }
.signin-stat--info { --signin-stat-color: var(--v-theme-info); }
.signin-stat--warning { --signin-stat-color: var(--v-theme-warning); }
.signin-stat--error { --signin-stat-color: var(--v-theme-error); }
.signin-stat__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-width: 0;
}
.signin-stat__label {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: rgba(var(--v-theme-on-surface), .62);
  font-size: .74rem;
  font-weight: 650;
  line-height: 1.25;
}
.signin-stat__icon {
  width: 28px;
  height: 28px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 9px;
  color: rgb(var(--signin-stat-color));
  background: rgba(var(--signin-stat-color), .13);
}
.signin-stat__value {
  margin-top: 10px;
  color: rgb(var(--signin-stat-color));
  font-size: clamp(1.12rem, 2.2vw, 1.55rem);
  font-weight: 780;
  line-height: 1.1;
  letter-spacing: -.01em;
  overflow-wrap: anywhere;
}
.signin-stat__meta {
  margin-top: 5px;
  color: rgba(var(--v-theme-on-surface), .54);
  font-size: .70rem;
  line-height: 1.35;
  overflow-wrap: anywhere;
}
.signin-card {
  overflow: hidden;
  background: rgba(var(--v-theme-surface), .28) !important;
  border-color: rgba(var(--v-theme-on-surface), .10) !important;
}
.signin-section-head {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
}
.signin-section-icon {
  width: 38px;
  height: 38px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 12px;
  color: rgb(var(--v-theme-primary));
  background: rgba(var(--v-theme-primary), .12);
  border: 1px solid rgba(var(--v-theme-primary), .16);
}
.signin-section-copy { min-width: 0; flex: 1; }
.signin-section-title {
  color: rgba(var(--v-theme-on-surface), .94);
  font-size: .96rem;
  font-weight: 720;
  line-height: 1.3;
  letter-spacing: 0;
}
.signin-section-subtitle {
  margin-top: 2px;
  color: rgba(var(--v-theme-on-surface), .54);
  font-size: .74rem;
  line-height: 1.4;
}
.signin-section-body { margin-top: 16px; }
.signin-info-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.signin-info-item {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  min-width: 0;
  padding: 12px 13px;
  border-radius: 13px;
  background: rgba(var(--v-theme-on-surface), .035);
  border: 1px solid rgba(var(--v-theme-on-surface), .06);
}
.signin-info-item__icon {
  width: 30px;
  height: 30px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 9px;
  color: rgb(var(--v-theme-primary));
  background: rgba(var(--v-theme-primary), .10);
}
.signin-info-item__copy { min-width: 0; }
.signin-info-item__label {
  color: rgba(var(--v-theme-on-surface), .52);
  font-size: .70rem;
  line-height: 1.25;
}
.signin-info-item__value {
  margin-top: 3px;
  color: rgba(var(--v-theme-on-surface), .90);
  font-size: .82rem;
  font-weight: 620;
  line-height: 1.4;
  overflow-wrap: anywhere;
}
.signin-table-wrap {
  overflow-x: auto;
  border-radius: 14px;
  border: 1px solid rgba(var(--v-theme-on-surface), .08);
  background: rgba(var(--v-theme-surface), .20);
}
.signin-table { min-width: 660px; }
.signin-table :deep(table) { table-layout: fixed; }
.signin-table th {
  height: 38px !important;
  padding: 0 12px !important;
  color: rgba(var(--v-theme-on-surface), .58) !important;
  background: rgba(var(--v-theme-on-surface), .035);
  font-size: .72rem !important;
  font-weight: 650 !important;
  letter-spacing: 0;
  white-space: nowrap;
}
.signin-table td {
  padding: 9px 12px !important;
  vertical-align: middle !important;
  color: rgba(var(--v-theme-on-surface), .78);
  font-size: .78rem;
  line-height: 1.4;
}
.signin-table tbody tr:last-child td { border-bottom: 0 !important; }
.signin-table__time { white-space: nowrap; font-variant-numeric: tabular-nums; color: rgba(var(--v-theme-on-surface), .62); }
.signin-table__message { overflow-wrap: anywhere; }
.signin-table__num { font-variant-numeric: tabular-nums; font-weight: 700; }
.signin-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 34px 16px 30px;
  border-radius: 14px;
  border: 1px dashed rgba(var(--v-theme-on-surface), .14);
  background: rgba(var(--v-theme-on-surface), .018);
}
.signin-empty__icon {
  width: 52px;
  height: 52px;
  display: grid;
  place-items: center;
  border-radius: 16px;
  color: rgb(var(--v-theme-primary));
  background: rgba(var(--v-theme-primary), .11);
}
.signin-empty__title {
  margin-top: 12px;
  color: rgba(var(--v-theme-on-surface), .88);
  font-size: .92rem;
  font-weight: 700;
}
.signin-empty__desc {
  margin-top: 5px;
  max-width: 420px;
  color: rgba(var(--v-theme-on-surface), .54);
  font-size: .76rem;
  line-height: 1.55;
}
@media (max-width: 720px) {
  .signin-ui { gap: 12px; }
  .signin-hero { padding: 18px 16px; border-radius: 17px; }
  .signin-hero__title { font-size: 1.25rem; }
  .signin-hero__avatar { width: 48px; height: 48px; border-radius: 15px; }
  .signin-info-grid { grid-template-columns: 1fr; }
  .signin-table { min-width: 620px; }
}
html[data-theme="transparent"] .signin-card,
.v-theme--transparent .signin-card,
html[data-theme="transparent"] .signin-table-wrap,
html[data-theme="transparent"] .signin-stat,
.v-theme--transparent .signin-table-wrap,
.v-theme--transparent .signin-stat {
  background-color: transparent !important;
  backdrop-filter: blur(var(--transparent-blur, 10px));
}
"""

FORM_CSS = r"""
.signin-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.signin-form-hero {
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 20px 22px;
  border-radius: 18px;
  border: 1px solid rgba(var(--v-theme-primary), .18);
  background:
    radial-gradient(circle at 10% 0%, rgba(var(--v-theme-primary), .24), transparent 45%),
    linear-gradient(135deg, rgba(var(--v-theme-primary), .13), rgba(var(--v-theme-surface), .50) 55%, rgba(var(--v-theme-info), .08));
  box-shadow: 0 16px 32px -26px rgba(var(--v-theme-primary), .75);
}
.signin-form-hero__main {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
  flex: 1 1 300px;
}
.signin-form-hero__avatar {
  width: 52px;
  height: 52px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 16px;
  color: rgb(var(--v-theme-primary));
  background: rgba(var(--v-theme-primary), .14);
  border: 1px solid rgba(var(--v-theme-primary), .24);
}
.signin-form-hero__copy { min-width: 0; }
.signin-form-hero__title {
  color: rgba(var(--v-theme-on-surface), .96);
  font-size: 1.12rem;
  font-weight: 760;
  line-height: 1.3;
  letter-spacing: -.01em;
}
.signin-form-hero__subtitle {
  margin-top: 4px;
  color: rgba(var(--v-theme-on-surface), .62);
  font-size: .80rem;
  line-height: 1.5;
}
.signin-form-hero__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}
.signin-form-section {
  background: rgba(var(--v-theme-surface), .28) !important;
  border-color: rgba(var(--v-theme-on-surface), .10) !important;
}
.signin-section-head {
  display: flex;
  align-items: center;
  gap: 11px;
  min-width: 0;
}
.signin-section-icon {
  width: 36px;
  height: 36px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 11px;
  color: rgb(var(--v-theme-primary));
  background: rgba(var(--v-theme-primary), .12);
  border: 1px solid rgba(var(--v-theme-primary), .16);
}
.signin-section-copy { min-width: 0; flex: 1; }
.signin-section-title {
  color: rgba(var(--v-theme-on-surface), .94);
  font-size: .96rem;
  font-weight: 720;
  line-height: 1.3;
  letter-spacing: 0;
}
.signin-section-subtitle {
  margin-top: 2px;
  color: rgba(var(--v-theme-on-surface), .54);
  font-size: .74rem;
  line-height: 1.4;
}
.signin-form-section__body { margin-top: 16px; }
.signin-form-note { line-height: 1.55; }
.signin-switch-tile {
  height: 100%;
  padding: 12px 14px;
  border-radius: 14px;
  border: 1px solid rgba(var(--v-theme-on-surface), .08);
  background: rgba(var(--v-theme-on-surface), .025);
  transition: border-color .18s ease, background .18s ease;
}
.signin-switch-tile:hover {
  border-color: rgba(var(--v-theme-primary), .22);
  background: rgba(var(--v-theme-primary), .035);
}
.signin-switch-tile .v-switch .v-label {
  color: rgba(var(--v-theme-on-surface), .90);
  font-size: .86rem;
  font-weight: 620;
  opacity: 1;
}
.signin-switch-tile__hint {
  margin: 2px 0 0 40px;
  color: rgba(var(--v-theme-on-surface), .52);
  font-size: .70rem;
  line-height: 1.4;
}
.signin-feature {
  height: 100%;
  min-width: 0;
  padding: 14px 14px 13px;
  border-radius: 14px;
  border: 1px solid rgba(var(--v-theme-on-surface), .07);
  background: rgba(var(--v-theme-on-surface), .022);
}
.signin-feature__top {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.signin-feature__icon {
  width: 30px;
  height: 30px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 10px;
  background: rgba(var(--v-theme-primary), .11);
  color: rgb(var(--v-theme-primary));
}
.signin-feature__title {
  color: rgba(var(--v-theme-on-surface), .90);
  font-size: .82rem;
  font-weight: 680;
  line-height: 1.3;
}
.signin-feature__desc {
  margin-top: 8px;
  color: rgba(var(--v-theme-on-surface), .54);
  font-size: .72rem;
  line-height: 1.55;
}
.signin-form .v-field {
  border-radius: 12px;
}
.signin-form .v-field__prepend-inner .v-icon {
  opacity: .78;
}
@media (max-width: 720px) {
  .signin-form { gap: 12px; }
  .signin-form-hero { padding: 17px 16px; border-radius: 16px; }
  .signin-form-hero__title { font-size: 1.02rem; }
}
html[data-theme="transparent"] .signin-form-section,
.v-theme--transparent .signin-form-section,
html[data-theme="transparent"] .signin-switch-tile,
html[data-theme="transparent"] .signin-feature,
.v-theme--transparent .signin-switch-tile,
.v-theme--transparent .signin-feature {
  background-color: rgba(var(--v-theme-surface), .10) !important;
  backdrop-filter: blur(var(--transparent-blur, 10px));
}
"""


def style_tag(css: str) -> dict[str, Any]:
    """构造原生 style 标签，供 PageRender/FormRender 注入样式。"""
    return {"component": "style", "text": css}


def icon(name: str, *, size: str = "small", color: Optional[str] = None, **props: Any) -> dict[str, Any]:
    """构造 VIcon 节点。"""
    icon_props: dict[str, Any] = {"size": size}
    if color:
        icon_props["color"] = color
    icon_props.update(props)
    return {"component": "VIcon", "props": icon_props, "text": name}


def chip(
    text: str,
    *,
    color: str = "primary",
    icon: Optional[str] = None,
    variant: str = "tonal",
    size: str = "small",
    **props: Any,
) -> dict[str, Any]:
    """构造 VChip 节点。"""
    chip_props: dict[str, Any] = {
        "color": color,
        "variant": variant,
        "size": size,
    }
    if icon:
        chip_props["prepend-icon"] = icon
    chip_props.update(props)
    return {"component": "VChip", "props": chip_props, "text": text}


def section_head(
    icon_name: str,
    title: str,
    subtitle: str = "",
    *,
    trailing: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """构造卡片标题行：图标 + 标题 + 副标题 + 可选右侧内容。"""
    copy: list[dict[str, Any]] = [
        {"component": "div", "props": {"class": "signin-section-title"}, "text": title}
    ]
    if subtitle:
        copy.append(
            {"component": "div", "props": {"class": "signin-section-subtitle"}, "text": subtitle}
        )
    content: list[dict[str, Any]] = [
        {
            "component": "div",
            "props": {"class": "signin-section-icon"},
            "content": [icon(icon_name, size="small")],
        },
        {"component": "div", "props": {"class": "signin-section-copy"}, "content": copy},
    ]
    if trailing is not None:
        content.append({"component": "VSpacer"})
        content.append(trailing)
    return {"component": "div", "props": {"class": "signin-section-head"}, "content": content}


def form_hero(
    title: str,
    subtitle: str,
    icon_name: str,
    *,
    chips: Iterable[dict[str, Any]] = (),
) -> dict[str, Any]:
    """构造配置页顶部的产品引导卡。"""
    return {
        "component": "div",
        "props": {"class": "signin-form-hero"},
        "content": [
            {
                "component": "div",
                "props": {"class": "signin-form-hero__main"},
                "content": [
                    {
                        "component": "div",
                        "props": {"class": "signin-form-hero__avatar"},
                        "content": [icon(icon_name, size="x-large")],
                    },
                    {
                        "component": "div",
                        "props": {"class": "signin-form-hero__copy"},
                        "content": [
                            {"component": "div", "props": {"class": "signin-form-hero__title"}, "text": title},
                            {"component": "div", "props": {"class": "signin-form-hero__subtitle"}, "text": subtitle},
                        ],
                    },
                ],
            },
            {
                "component": "div",
                "props": {"class": "signin-form-hero__chips"},
                "content": list(chips),
            },
        ],
    }


def form_section(
    icon_name: str,
    title: str,
    subtitle: str,
    body: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    """构造带标题的配置分区卡片。"""
    return {
        "component": "VCard",
        "props": {"variant": "outlined", "rounded": "xl", "class": "signin-form-section"},
        "content": [
            {
                "component": "VCardText",
                "props": {"class": "pa-4 pa-sm-5"},
                "content": [
                    section_head(icon_name, title, subtitle),
                    {
                        "component": "div",
                        "props": {"class": "signin-form-section__body"},
                        "content": list(body),
                    },
                ],
            }
        ],
    }


def switch_tile(model: str, label: str, hint: str, icon_name: str, color: str = "primary") -> dict[str, Any]:
    """构造开关卡片。"""
    return {
        "component": "div",
        "props": {"class": "signin-switch-tile"},
        "content": [
            {
                "component": "VSwitch",
                "props": {
                    "model": model,
                    "label": label,
                    "color": color,
                    "inset": True,
                    "hide-details": True,
                    "density": "comfortable",
                    "prepend-icon": icon_name,
                },
            },
            {"component": "div", "props": {"class": "signin-switch-tile__hint"}, "text": hint},
        ],
    }


def feature_tile(icon_name: str, title: str, desc: str) -> dict[str, Any]:
    """构造工作方式/能力说明小卡片。"""
    return {
        "component": "div",
        "props": {"class": "signin-feature"},
        "content": [
            {
                "component": "div",
                "props": {"class": "signin-feature__top"},
                "content": [
                    {
                        "component": "div",
                        "props": {"class": "signin-feature__icon"},
                        "content": [icon(icon_name, size="small")],
                    },
                    {"component": "div", "props": {"class": "signin-feature__title"}, "text": title},
                ],
            },
            {"component": "div", "props": {"class": "signin-feature__desc"}, "text": desc},
        ],
    }


def form_note(text: str, *, type_: str = "info", icon_name: str = "mdi-information-outline") -> dict[str, Any]:
    """构造配置页说明提示。"""
    return {
        "component": "VAlert",
        "props": {
            "type": type_,
            "variant": "tonal",
            "density": "comfortable",
            "rounded": "lg",
            "prepend-icon": icon_name,
            "text": text,
            "class": "signin-form-note",
        },
    }


def hero(
    eyebrow: str,
    title: str,
    message: str,
    *,
    level: str,
    icon_name: str,
    status: dict[str, Any],
    meta: Iterable[tuple[str, str]] = (),
) -> dict[str, Any]:
    """构造详情页顶部状态 Hero 卡。"""
    meta_items = [
        {
            "component": "div",
            "props": {"class": "signin-hero__meta-item"},
            "content": [
                icon(icon_name, size="x-small"),
                {"component": "span", "text": text},
            ],
        }
        for icon_name, text in meta
    ]
    return {
        "component": "div",
        "props": {"class": f"signin-hero signin-hero--{level}"},
        "content": [
            {
                "component": "div",
                "props": {"class": "signin-hero__top"},
                "content": [
                    {
                        "component": "div",
                        "props": {"class": "signin-hero__brand"},
                        "content": [
                            {
                                "component": "div",
                                "props": {"class": "signin-hero__avatar"},
                                "content": [icon(icon_name, size="x-large")],
                            },
                            {
                                "component": "div",
                                "props": {"class": "signin-hero__copy"},
                                "content": [
                                    {"component": "div", "props": {"class": "signin-hero__eyebrow"}, "text": eyebrow},
                                    {"component": "div", "props": {"class": "signin-hero__title"}, "text": title},
                                    {"component": "div", "props": {"class": "signin-hero__message"}, "text": message},
                                ],
                            },
                        ],
                    },
                    status,
                ],
            },
            {"component": "div", "props": {"class": "signin-hero__meta"}, "content": meta_items},
        ],
    }


def stat_card(label: str, value: str, meta: str, icon_name: str, color: str) -> dict[str, Any]:
    """构造顶部指标卡。"""
    return {
        "component": "div",
        "props": {"class": f"signin-stat signin-stat--{color}"},
        "content": [
            {
                "component": "div",
                "props": {"class": "signin-stat__top"},
                "content": [
                    {"component": "div", "props": {"class": "signin-stat__label"}, "text": label},
                    {
                        "component": "div",
                        "props": {"class": "signin-stat__icon"},
                        "content": [icon(icon_name, size="small")],
                    },
                ],
            },
            {"component": "div", "props": {"class": "signin-stat__value"}, "text": str(value)},
            {"component": "div", "props": {"class": "signin-stat__meta"}, "text": str(meta)},
        ],
    }


def section_card(
    icon_name: str,
    title: str,
    subtitle: str,
    body: Iterable[dict[str, Any]],
    *,
    trailing: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """构造详情页内容分区卡片。"""
    return {
        "component": "VCard",
        "props": {"variant": "outlined", "rounded": "xl", "class": "signin-card"},
        "content": [
            {
                "component": "VCardText",
                "props": {"class": "pa-4 pa-sm-5"},
                "content": [
                    section_head(icon_name, title, subtitle, trailing=trailing),
                    {
                        "component": "div",
                        "props": {"class": "signin-section-body"},
                        "content": list(body),
                    },
                ],
            }
        ],
    }


def info_grid(items: Iterable[tuple[str, str, str]]) -> dict[str, Any]:
    """构造运行配置信息网格，每项为 (图标, 标签, 值)。"""
    children = [
        {
            "component": "div",
            "props": {"class": "signin-info-item"},
            "content": [
                {
                    "component": "div",
                    "props": {"class": "signin-info-item__icon"},
                    "content": [icon(icon_name, size="x-small")],
                },
                {
                    "component": "div",
                    "props": {"class": "signin-info-item__copy"},
                    "content": [
                        {"component": "div", "props": {"class": "signin-info-item__label"}, "text": label},
                        {"component": "div", "props": {"class": "signin-info-item__value"}, "text": str(value)},
                    ],
                },
            ],
        }
        for icon_name, label, value in items
    ]
    return {"component": "div", "props": {"class": "signin-info-grid"}, "content": children}


def td_text(text: str, *, class_name: str = "") -> dict[str, Any]:
    """构造纯文本表格单元格。"""
    props: dict[str, Any] = {}
    if class_name:
        props["class"] = class_name
    return {"component": "td", "props": props, "text": str(text)}


def td_content(children: Iterable[dict[str, Any]], *, class_name: str = "") -> dict[str, Any]:
    """构造包含组件的表格单元格。"""
    props: dict[str, Any] = {}
    if class_name:
        props["class"] = class_name
    return {"component": "td", "props": props, "content": list(children)}


def history_table(headers: Iterable[str], rows: Iterable[Iterable[dict[str, Any]]]) -> dict[str, Any]:
    """构造带滚动容器的执行记录表格。"""
    header_cells = [
        {"component": "th", "props": {"class": "text-start"}, "text": header}
        for header in headers
    ]
    body_rows = [{"component": "tr", "content": list(row)} for row in rows]
    return {
        "component": "div",
        "props": {"class": "signin-table-wrap"},
        "content": [
            {
                "component": "VTable",
                "props": {"hover": True, "density": "compact", "class": "signin-table"},
                "content": [
                    {
                        "component": "thead",
                        "content": [{"component": "tr", "content": header_cells}],
                    },
                    {"component": "tbody", "content": body_rows},
                ],
            }
        ],
    }


def empty_state(icon_name: str, title: str, desc: str) -> dict[str, Any]:
    """构造无数据时的居中空状态。"""
    return {
        "component": "div",
        "props": {"class": "signin-empty"},
        "content": [
            {
                "component": "div",
                "props": {"class": "signin-empty__icon"},
                "content": [icon(icon_name, size="x-large")],
            },
            {"component": "div", "props": {"class": "signin-empty__title"}, "text": title},
            {"component": "div", "props": {"class": "signin-empty__desc"}, "text": desc},
        ],
    }
