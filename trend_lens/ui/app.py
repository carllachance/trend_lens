from __future__ import annotations

from datetime import date
from pathlib import Path

import panel as pn
import polars as pl

from trend_lens.agent.investigator import InvestigationService
from trend_lens.config import SourceBinding, load_config, save_config
from trend_lens.data.mapping import CANONICAL_FIELDS, guess_mapping, inspect_parquet_schema
from trend_lens.providers.registry import ModelGateway, ProviderRegistry

pn.extension("tabulator", sizing_mode="stretch_width")


class TrendLensApp:
    def __init__(self, data_root: str) -> None:
        self.data_root = data_root
        self.config = load_config()
        self.gateway = ModelGateway(ProviderRegistry())
        self.investigation_service = InvestigationService(data_root=data_root)
        self.current_result = None
        self.mapping_widgets: dict[str, pn.widgets.Select] = {}
        self.available_columns: list[str] = []

        self.provider_switch = pn.widgets.RadioButtonGroup(
            name="Model Backend",
            options={"Home / OpenAI": "home", "Work / Eliza": "work"},
            value=self.config.active_profile,
            button_type="primary",
        )
        self.provider_badge = pn.pane.HTML("")
        self.source_switch = pn.widgets.RadioButtonGroup(
            name="Data Source",
            options={"Synthetic Demo": "synthetic", "Map Parquet": "mapped"},
            value="synthetic",
            button_type="light",
        )
        self.source_summary = pn.pane.HTML("")
        self.file_selector = pn.widgets.FileSelector(directory=str(Path.cwd()), only_files=False)
        self.load_source_button = pn.widgets.Button(name="Load Fields", button_type="light")
        self.date_selector = pn.widgets.DatePicker(name="Business Date", value=None)
        self.refresh_button = pn.widgets.Button(name="Run Transformations", button_type="primary")
        self.episode_select = pn.widgets.Select(name="Episode", options={})
        self.explanation_pane = pn.pane.HTML("", styles={"background": "#F8FAFC", "padding": "12px", "border": "1px solid #D6DEE8", "border-radius": "8px"})
        self.evidence_table = pn.widgets.Tabulator(pagination=None, disabled=True)
        self.chart_column = pn.Column()
        self.mapping_card = pn.Card(title="Field Mapping", collapsed=False, styles={"background": "#F8FAFC"})
        self.advanced_toggle = pn.widgets.Toggle(name="Provider Settings", value=False, button_type="light")
        self.work_token_input = pn.widgets.PasswordInput(name="JWT Token")
        self.work_env_input = pn.widgets.TextInput(name="Environment")
        self.work_model_input = pn.widgets.TextInput(name="Model")
        self.work_base_url_input = pn.widgets.TextInput(name="Base URL")
        self.home_model_input = pn.widgets.TextInput(name="Home Model")
        self.home_base_url_input = pn.widgets.TextInput(name="Home Base URL")
        self.save_config_button = pn.widgets.Button(name="Save Settings", button_type="light")
        self.status_line = pn.pane.HTML("")
        self.advanced_card = pn.Card(title="Advanced Provider Settings", collapsed=True, visible=False, styles={"background": "#F8FAFC"})

        self._build_mapping_widgets()
        self._wire_events()
        self._sync_config_to_widgets()
        self._restore_source_binding()

    def _build_mapping_widgets(self) -> None:
        rows = []
        for canonical, description in CANONICAL_FIELDS:
            widget = pn.widgets.Select(name=canonical, options=[])
            self.mapping_widgets[canonical] = widget
            widget.param.watch(self._on_mapping_changed, "value")
            rows.append(
                pn.Row(
                    pn.pane.Markdown(f"**`{canonical}`**  \n{description}", width=240),
                    widget,
                )
            )
        self.mapping_card.objects = rows

    def _wire_events(self) -> None:
        self.provider_switch.param.watch(self._on_provider_switch, "value")
        self.source_switch.param.watch(self._on_source_switch, "value")
        self.load_source_button.on_click(self._load_source_schema)
        self.refresh_button.on_click(self._run_investigation)
        self.episode_select.param.watch(self._on_episode_selected, "value")
        self.advanced_toggle.param.watch(self._toggle_advanced, "value")
        self.save_config_button.on_click(self._save_settings)

    def _sync_config_to_widgets(self) -> None:
        home = self.config.profiles["home"]
        work = self.config.profiles["work"]
        self.home_model_input.value = home.model
        self.home_base_url_input.value = home.base_url
        self.work_token_input.value = work.auth_token
        self.work_env_input.value = work.environment
        self.work_model_input.value = work.model
        self.work_base_url_input.value = work.base_url
        self.advanced_card.objects = [
            pn.Row(self.home_base_url_input, self.home_model_input),
            pn.Row(self.work_base_url_input, self.work_model_input),
            pn.Row(self.work_env_input, self.work_token_input),
            pn.Row(self.save_config_button),
        ]
        self._update_provider_badge()

    def _selected_source_path(self) -> str | None:
        if self.source_switch.value == "synthetic":
            return str(Path(self.data_root) / "events")
        if not self.file_selector.value:
            return None
        return self.file_selector.value[0]

    def _current_mapping(self) -> dict[str, str]:
        return {canonical: widget.value for canonical, widget in self.mapping_widgets.items() if widget.value}

    def _binding_for_active_profile(self) -> SourceBinding:
        return self.config.get_source_binding(self.provider_switch.value)

    def _persist_source_binding(self) -> None:
        binding = self._binding_for_active_profile()
        binding.source_mode = self.source_switch.value
        binding.source_path = "" if self.source_switch.value == "synthetic" else (self._selected_source_path() or binding.source_path)
        binding.mapping = self._current_mapping()
        save_config(self.config)

    def _restore_source_binding(self) -> None:
        binding = self._binding_for_active_profile()
        self.source_switch.value = binding.source_mode or "synthetic"
        self.file_selector.visible = self.source_switch.value == "mapped"
        self.load_source_button.visible = self.source_switch.value == "mapped"
        if binding.source_path:
            path = Path(binding.source_path)
            if path.exists():
                self.file_selector.directory = str(path.parent if path.is_file() else path)
                self.file_selector.value = [str(path)]
        self._load_source_schema(preferred_mapping=binding.mapping)

    def _load_source_schema(self, _event=None, preferred_mapping: dict[str, str] | None = None) -> None:
        try:
            source_path = self._selected_source_path()
            if not source_path or not Path(source_path).exists():
                self.status_line.object = "<span style='color:#A23E48'>Pick a parquet file or directory first.</span>"
                return
            self.available_columns = inspect_parquet_schema(source_path)
            inferred = guess_mapping(self.available_columns)
            merged = inferred | (preferred_mapping or {})
            self._apply_mapping_options(self.available_columns, merged)
            self._update_source_summary(source_path)
            self._load_available_dates()
            self._persist_source_binding()
            if self.date_selector.value:
                self._run_investigation()
        except Exception as exc:
            self.status_line.object = f"<span style='color:#A23E48'>Could not inspect source fields: {exc}</span>"

    def _apply_mapping_options(self, columns: list[str], inferred: dict[str, str]) -> None:
        options = [""] + columns
        for canonical, widget in self.mapping_widgets.items():
            widget.options = options
            widget.value = inferred.get(canonical, canonical if canonical in columns else "")

    def _update_source_summary(self, source_path: str) -> None:
        mapped = sum(1 for _, widget in self.mapping_widgets.items() if widget.value)
        source_kind = "Synthetic demo lake" if self.source_switch.value == "synthetic" else "Mapped parquet source"
        profile_label = self.config.profiles[self.provider_switch.value].label
        self.source_summary.object = (
            "<div style='padding:10px 12px; border-radius:8px; background:#F8FAFC; border:1px solid #D6DEE8;'>"
            f"<b>{source_kind}</b><br>"
            f"<b>Saved for:</b> {profile_label}<br>"
            f"<b>Path:</b> {source_path}<br>"
            f"<b>Columns found:</b> {len(self.available_columns)}<br>"
            f"<b>Mapped fields:</b> {mapped} / {len(CANONICAL_FIELDS)}"
            "</div>"
        )

    def _load_available_dates(self) -> None:
        dates = self.investigation_service.available_business_dates(
            source_mode=self.source_switch.value,
            source_path=self._selected_source_path(),
            mapping=self._current_mapping(),
        )
        self.date_selector.value = dates[-1] if dates else None

    def _on_source_switch(self, _event) -> None:
        is_mapped = self.source_switch.value == "mapped"
        self.file_selector.visible = is_mapped
        self.load_source_button.visible = is_mapped
        self._persist_source_binding()
        self._load_source_schema(preferred_mapping=self._binding_for_active_profile().mapping)

    def _on_provider_switch(self, _event) -> None:
        self.config.active_profile = self.provider_switch.value
        save_config(self.config)
        self._update_provider_badge()
        self._restore_source_binding()

    def _on_mapping_changed(self, _event) -> None:
        if self.available_columns:
            self._persist_source_binding()
            source_path = self._selected_source_path()
            if source_path:
                self._update_source_summary(source_path)

    def _toggle_advanced(self, _event) -> None:
        self.advanced_card.visible = self.advanced_toggle.value
        self.advanced_card.collapsed = not self.advanced_toggle.value

    def _save_settings(self, _event=None) -> None:
        home = self.config.profiles["home"]
        work = self.config.profiles["work"]
        home.model = self.home_model_input.value
        home.base_url = self.home_base_url_input.value
        work.auth_token = self.work_token_input.value
        work.environment = self.work_env_input.value
        work.model = self.work_model_input.value
        work.base_url = self.work_base_url_input.value
        save_config(self.config)
        self._update_provider_badge()
        self.status_line.object = "<span style='color:#2D6A4F'>Saved local provider settings.</span>"

    def _update_provider_badge(self) -> None:
        profile = self.config.get_active_profile()
        self.provider_badge.object = (
            "<div style='padding:10px 12px; border-radius:8px; background:#16324F; color:white;'>"
            f"<b>Active Model Backend:</b> {profile.label} | <b>Model:</b> {profile.model or 'not set'} | "
            f"<b>Environment:</b> {profile.environment or 'default'}"
            "</div>"
        )

    def _run_investigation(self, _event=None) -> None:
        if not self.date_selector.value:
            self.status_line.object = "<span style='color:#A23E48'>No business date is available for the selected source.</span>"
            return
        result = self.investigation_service.investigate(
            self.date_selector.value,
            source_mode=self.source_switch.value,
            source_path=self._selected_source_path(),
            mapping=self._current_mapping(),
        )
        self.current_result = result
        self.episode_select.options = {episode.episode_id: episode.episode_id for episode in result.detection.episodes}
        self.episode_select.value = result.selected_episode_id
        self.status_line.object = f"<span>Found {len(result.detection.episodes)} candidate episodes for {self.date_selector.value}.</span>"
        self._render_result()

    def _on_episode_selected(self, _event) -> None:
        if not self.current_result or not self.episode_select.value or not self.date_selector.value:
            return
        self.current_result = self.investigation_service.investigate(
            self.date_selector.value,
            episode_id=self.episode_select.value,
            source_mode=self.source_switch.value,
            source_path=self._selected_source_path(),
            mapping=self._current_mapping(),
        )
        self._render_result()

    def _render_result(self) -> None:
        result = self.current_result
        if not result or not result.narrative:
            self.explanation_pane.object = "<b>No episode selected.</b>"
            self.chart_column.objects = [pn.pane.Markdown("No charts yet.")]
            self.evidence_table.value = pl.DataFrame().to_pandas()
            return

        episode = next(ep for ep in result.detection.episodes if ep.episode_id == result.selected_episode_id)
        narrative = result.narrative
        diagnostics = "".join([f"<li>{item}</li>" for item in narrative.extra_analysis]) or "<li>No extra bounded analysis was needed.</li>"
        self.explanation_pane.object = f"""
        <div>
          <div style='font-size:18px; font-weight:700; margin-bottom:10px;'>{episode.episode_id}</div>
          <p><b>So what:</b> {narrative.so_what}</p>
          <p><b>Why it caught attention:</b> {narrative.why_attention}</p>
          <p><b>What the test result means:</b> {narrative.test_meaning}</p>
          <p><b>Why that matters:</b> {narrative.why_matter}</p>
          <p><b>What shows recovery:</b> {narrative.recovery}</p>
          <p><b>Additional analysis:</b></p>
          <ul>{diagnostics}</ul>
        </div>
        """
        self.evidence_table.value = pl.DataFrame(
            [{"metric": item.metric, "evidence": item.plain_language, "value": item.value, "baseline": item.baseline, "severity": item.severity} for item in episode.evidence_for]
        ).to_pandas()
        self.chart_column.objects = result.chart_packet.views if result.chart_packet else [pn.pane.Markdown("No chart packet generated.")]

    def view(self):
        data_source_card = pn.Card(
            self.source_switch,
            self.source_summary,
            self.file_selector,
            self.load_source_button,
            self.mapping_card,
            title="Data Source",
            collapsed=False,
            styles={"background": "#FFFFFF"},
        )
        self.file_selector.visible = False
        self.load_source_button.visible = False

        sidebar = pn.Column(
            pn.pane.Markdown("## Trend Lens"),
            self.provider_switch,
            self.provider_badge,
            data_source_card,
            pn.Row(self.date_selector, self.refresh_button),
            self.episode_select,
            self.advanced_toggle,
            self.advanced_card,
            self.status_line,
            width=460,
        )
        detail_tabs = pn.Tabs(
            ("Explanation", self.explanation_pane),
            ("Charts", pn.Column(self.chart_column, sizing_mode="stretch_both")),
            ("Evidence", self.evidence_table),
        )
        return pn.template.FastListTemplate(
            title="Trend Lens",
            header_background="#16324F",
            accent_base_color="#A23E48",
            sidebar=[sidebar],
            main=[detail_tabs],
        )
