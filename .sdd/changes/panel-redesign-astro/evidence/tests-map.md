# Tests de hoy del panel y su equivalente en el panel nuevo (REQ-022)

Estado de cada fila: **equivalente** (lo cubre un test nuevo `test_panel_ui_*`, uno ya existente del panel nuevo o uno de Node), **se adapta** (el test se queda pero hay que quitarle la parte que lee la plantilla vieja), **se queda** (no depende de la plantilla) y **se retira**.

Los tests de Node están en `frontend/apps/panel/test/` y los corre `test_panel_frontend::test_the_front_passes_its_own_tests`.

## `tests/test_dashboard_ui.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_table_pagination_changes_the_rows` | la paginación cambia las filas | equivalente | `test_panel_ui_detail::test_pagination_changes_the_rows_and_stops_at_both_ends` |
| `test_changing_the_range_refetches_the_data_and_resets_the_page` | cambiar el rango vuelve a pedir y vuelve a la página 1 | equivalente | `test_panel_ui_controls::test_each_preset_asks_the_three_routes_for_the_same_local_range`; `test_panel_ui_detail::test_a_new_range_goes_back_to_the_first_page` |
| `test_the_custom_range_shows_both_date_fields` | el rango personalizado enseña las dos fechas | equivalente | `test_panel_ui_controls::test_the_custom_range_shows_two_dates_and_asks_for_the_whole_last_day` |
| `test_all_headers_share_the_family` | misma familia en las cabeceras | se retira | tipografía del marcado viejo (varias familias); el panel nuevo lleva una sola familia empaquetada y el aspecto se revisa con capturas (REQ-025) |
| `test_the_daemon_chip_looks_like_its_twins` | familia del chip «DAEMON MCP» | se retira | tipografía del marcado viejo (varias familias); el panel nuevo lleva una sola familia empaquetada y el aspecto se revisa con capturas (REQ-025) |
| `test_the_empty_processes_row_looks_like_the_other_empties` | familia de la fila vacía de procesos | se retira | tipografía del marcado viejo (varias familias); el panel nuevo lleva una sola familia empaquetada y el aspecto se revisa con capturas (REQ-025) |
| `test_the_hooks_note_is_prose_in_Inter` | la nota de hooks va en el diálogo, no en la tarjeta | equivalente | `test_panel_ui_dialogs::test_a_dialog_opens_and_closes_and_the_focus_comes_back[hooks]` |
| `test_the_first_column_of_hooks_and_clients_is_mono` | primera columna en monoespaciada | se retira | tipografía del marcado viejo (varias familias); el panel nuevo lleva una sola familia empaquetada y el aspecto se revisa con capturas (REQ-025) |
| `test_buttons_inherit_the_body_family` | los botones heredan la familia | se retira | tipografía del marcado viejo (varias familias); el panel nuevo lleva una sola familia empaquetada y el aspecto se revisa con capturas (REQ-025) |
| `test_the_font_stylesheet_requests_JetBrains_Mono_400` | la hoja de Google Fonts pide JetBrains Mono 400 | se retira | tipografía del marcado viejo (varias familias); el panel nuevo lleva una sola familia empaquetada y el aspecto se revisa con capturas (REQ-025) |
| `test_the_hero_KPI_shows_the_net_and_the_hint_the_gross_and_returned` | neto, bruto y devuelto | equivalente | `test_panel_ui_saving::test_the_figures_of_the_range` |
| `test_who_delegated_shows_the_client_net` | ahorro neto por cliente | equivalente | `test_panel_ui_detail::test_who_delegated_lists_each_client_with_its_figures`; nota: el nuevo fija llamadas, reparto y llamadas del mod; el neto por cliente no se comprueba con valor |
| `test_latency_is_in_seconds` | latencia en segundos con coma | equivalente | `test_panel_ui_saving::test_the_figures_of_the_range`; `test_panel_ui_detail::test_a_row_of_activity_says_what_was_delegated` |
| `test_cards_only_use_the_panel_fonts` | ninguna tarjeta usa una fuente ajena | se retira | tipografía del marcado viejo (varias familias); el panel nuevo lleva una sola familia empaquetada y el aspecto se revisa con capturas (REQ-025) |
| `test_cost_quota_and_image_cards_carry_figures_not_paragraphs` | coste, cuota e imágenes como cifras | equivalente | `test_panel_ui_saving::test_cost_shows_the_two_figures_the_tokens_and_the_breakdown`; `test_panel_ui_saving::test_quota_shows_the_calibrated_window_and_says_the_other_is_not`; `test_panel_ui_saving::test_images_of_the_range_come_from_the_log` |
| `test_the_info_dialog_carries_the_text_and_closes_with_esc` | el diálogo de coste y su cierre con Escape | equivalente | `test_panel_ui_dialogs::test_a_dialog_opens_and_closes_and_the_focus_comes_back`; `test_panel_ui_dialogs::test_the_explanation_says_machine_values_in_words` |
| `test_the_calibrated_quota_appears_as_a_meter` | cuota calibrada como medidor | equivalente | `test_panel_ui_saving::test_quota_shows_the_calibrated_window_and_says_the_other_is_not` |
| `test_native_controls_follow_the_theme` | `color-scheme` sigue al tema | equivalente | `test_panel_ui_controls::test_the_theme_button_wins_over_the_system_and_is_remembered`; `test_panel_ui_controls::test_without_a_choice_the_theme_follows_the_system` |
| `test_without_a_saved_choice_the_theme_follows_the_system` | tema del sistema sin elección | equivalente | `test_panel_ui_controls::test_without_a_choice_the_theme_follows_the_system` |
| `test_a_saved_choice_beats_the_system` | la elección guardada manda | equivalente | `test_panel_ui_controls::test_the_theme_button_wins_over_the_system_and_is_remembered` |
| `test_the_kpi_unit_is_not_cut_off` | la unidad de la cifra no se corta | equivalente | `test_panel_ui_layout::test_huge_figures_and_long_names_stay_in_their_box` |
| `test_kpi_cards_keep_their_width_with_a_huge_figure` | las tarjetas KPI no cambian de ancho (la geometría de tarjetas ya no existe) | equivalente | `test_panel_ui_layout::test_huge_figures_and_long_names_stay_in_their_box`; `test_panel_ui_layout::test_no_horizontal_scroll`; `test_panel_ui_saving::test_the_figures_of_the_range` |
| `test_kpi_edges_line_up_with_the_panels_above` | bordes de las tarjetas KPI alineados (la geometría de tarjetas ya no existe) | equivalente | `test_panel_ui_layout::test_huge_figures_and_long_names_stay_in_their_box`; `test_panel_ui_layout::test_no_horizontal_scroll`; `test_panel_ui_saving::test_the_figures_of_the_range` |
| `test_large_figures_keep_clear_of_the_next_column` | cifras grandes no pisan la columna de al lado | equivalente | `test_panel_ui_layout::test_huge_figures_and_long_names_stay_in_their_box` |
| `test_no_table_shows_internal_keys` | las tablas dicen etiquetas, no claves internas | equivalente | `test_panel_ui_detail::test_active_hooks_show_what_they_suggested`; `test_panel_ui_detail::test_who_delegated_lists_each_client_with_its_figures`; Node `rows.test.ts` «labels: known values, old ones and unknown ones» |
| `test_all_tables_share_typography_per_column` | tipografía por columna en las tablas | se retira | tipografía del marcado viejo (varias familias); el panel nuevo lleva una sola familia empaquetada y el aspecto se revisa con capturas (REQ-025) |
| `test_the_hooks_note_is_in_the_dialog` | la explicación de hooks está en su diálogo | equivalente | `test_panel_ui_dialogs::test_a_dialog_opens_and_closes_and_the_focus_comes_back[hooks]` |
| `test_the_kpi_row_is_symmetric_and_uses_decimal_comma` | simetría de la fila KPI y coma decimal (la geometría de tarjetas ya no existe) | equivalente | `test_panel_ui_layout::test_huge_figures_and_long_names_stay_in_their_box`; `test_panel_ui_layout::test_no_horizontal_scroll`; `test_panel_ui_saving::test_the_figures_of_the_range` |
| `test_system_shows_the_gpu_load_as_a_bar` | carga de GPU como fila con barra | equivalente | `test_panel_ui_now::test_the_system_shows_memory_gpu_and_processes` |
| `test_the_range_selector_arrow_does_not_move_on_hover` | la flecha del selector (imagen de fondo) no se pierde | se retira | detalle de CSS del `.btn` viejo |
| `test_the_hero_line_does_not_overlap_its_hint` | la línea de tendencia no pisa la pista | se retira | en el panel nuevo la tendencia es una figura aparte en el flujo, no una capa sobre el texto |
| `test_backend_and_in_flight_speak_spanish` | estados de modelo, trozo y rendimiento en español | equivalente | `test_panel_ui_now::test_the_backend_says_its_state_origin_version_and_models`; `test_panel_ui_now::test_calls_are_grouped_by_state_with_their_wait_piece_host_and_job`; `test_panel_ui_now::test_performance_and_tools_of_the_backend` |
| `test_inflight_text_is_legible_in_light_and_dark` | contraste AA de lo que está en curso | equivalente | `test_panel_ui_layout::test_every_text_is_readable_at_level_aa` |
| `test_activity_badge_text_is_legible_in_light_and_dark` | contraste AA de las marcas de actividad | equivalente | `test_panel_ui_layout::test_every_text_is_readable_at_level_aa` |
| `test_inflight_rows_keep_time_and_chars_on_one_line` | filas en curso sin partir tiempo y tamaño | equivalente | `test_panel_ui_layout::test_huge_figures_and_long_names_stay_in_their_box`; nota: ya no se exige una sola línea de igual alto (diseño nuevo) |
| `test_inflight_rows_with_long_names_are_not_cut_or_overlapping` | nombres largos sin cortes ni solapes | equivalente | `test_panel_ui_layout::test_huge_figures_and_long_names_stay_in_their_box`; `test_panel_ui_layout::test_no_horizontal_scroll` |
| `test_the_input_origin_legend_is_in_spanish` | leyenda del origen de la entrada traducida | equivalente | `test_panel_ui_series::test_every_chart_adds_up_to_the_totals_of_the_range` |
| `test_there_is_no_longer_a_card_for_where_the_compute_ran` | que no vuelva la tarjeta quitada | se retira | guarda de un borrado del panel viejo; el nuevo nunca la tuvo |
| `test_in_CI_this_module_can_NOT_be_skipped` | que el módulo no se salte en CI | se retira | `panel_ui.serve` ya no convierte la falta de navegador en salto: el test falla |
| `test_the_tests_switch_requests_all_three_with_the_parameter` | interruptor de pruebas, punto y diálogo | equivalente | `test_panel_ui_controls::test_the_tests_switch_is_sent_and_remembered`; `test_panel_ui_detail::test_test_runs_are_left_out_until_asked_for`; `test_panel_ui_dialogs::test_the_tests_explanation_counts_what_is_left_out` |
| `test_the_first_paint_follows_the_browser_language` | idioma del navegador al abrir | equivalente | `test_panel_ui_controls::test_the_first_paint_follows_the_browser_language` |
| `test_the_selector_switches_without_reload_and_is_remembered` | cambiar idioma sin recargar y recordarlo | equivalente | `test_panel_ui_controls::test_the_language_changes_without_reload_and_is_remembered` |
| `test_two_visitors_in_two_languages_against_one_daemon` | dos visitantes en dos idiomas | equivalente | `test_panel_ui_controls::test_two_visitors_get_their_own_language_from_one_daemon` |
| `test_one_word_left_in_spanish_is_caught_in_the_english_DOM` | nada en español en la página en inglés | equivalente | `test_panel_ui_controls::test_no_spanish_text_is_left_on_the_english_page` |
| `test_without_the_spanish_locale_the_spanish_asserts_fail` | control de los asserts en español del módulo | se retira | control propio del módulo viejo; los tests nuevos fijan idioma por página y el control está en `test_no_spanish_text_is_left_on_the_english_page` |
| `test_with_local_storage_blocked_the_selector_still_works` | sin `localStorage` todo funciona en la visita | equivalente | `test_panel_ui_controls::test_with_storage_blocked_every_choice_works_for_the_visit` |
| `test_event_row_opens_dialog_with_enter` | Enter abre el detalle, sin filas vacías; Escape cierra | equivalente | `test_panel_ui_detail::test_the_detail_of_a_delegation_opens_with_enter_and_has_no_empty_rows`; Node `rows.test.ts` «the detail only has rows for what the event has» |

## `tests/test_dashboard_project_filter.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_build_query_carries_the_project_as_a_fourth_argument` | la consulta lleva el proyecto | equivalente | Node `range.test.ts` «one query for the three requests»; `test_panel_ui_controls::test_the_project_filters_the_whole_range_and_is_not_remembered` |
| `test_the_three_requests_carry_the_same_project` | las tres peticiones llevan el mismo proyecto | equivalente | `test_panel_ui_controls::test_the_project_filters_the_whole_range_and_is_not_remembered` |
| `test_the_card_lists_each_project_with_its_name_or_its_fallback` | nombre o respaldo de cada proyecto | equivalente | `test_panel_ui_detail::test_projects_are_listed_with_their_name_or_the_fallback` |
| `test_the_fallbacks_are_in_english_too` | respaldos en inglés | equivalente | `test_panel_frontend::test_every_text_asked_for_is_in_the_catalogue`; `test_panel_ui_controls::test_no_spanish_text_is_left_on_the_english_page` |
| `test_a_hostile_name_reaches_the_card_escaped_and_the_option_as_text` | nombre hostil como texto | equivalente | `test_panel_ui_security::test_hostile_names_are_painted_as_text` |
| `test_the_tooltip_is_the_escaped_path_when_known_and_else_the_hash` | `title` con la ruta o el hash | equivalente | `test_panel_ui_detail::test_projects_are_listed_with_their_name_or_the_fallback`; `test_panel_ui_security::test_hostile_names_are_painted_as_text`; nota: el respaldo al hash no se comprueba |
| `test_the_chosen_project_stays_an_option_and_its_row_is_marked` | el elegido sigue como opción y marcado | equivalente | `test_panel_ui_controls::test_the_project_filters_the_whole_range_and_is_not_remembered` |
| `test_without_projects_the_card_hides` | sin proyectos, el bloque se oculta | equivalente | `test_panel_ui_detail::test_clients_and_projects_hide_without_rows` |
| `test_the_card_has_three_caller_columns_and_no_unknown_when_it_is_zero` | columnas de quién llamó; sin «desconocido» a cero | equivalente | `test_panel_ui_detail::test_who_delegated_lists_each_client_with_its_figures` |
| `test_the_unknown_column_shows_only_when_some_row_has_it` | la columna «desconocido» solo si alguna fila la tiene | equivalente | `test_panel_ui_detail::test_the_unknown_caller_column_shows_only_with_data` |
| `test_the_net_column_stays_the_fourth` | el neto en la cuarta celda | se retira | solo servía a otros tests del marcado viejo |
| `test_the_project_selector_filters_the_whole_panel` | el selector filtra todo y no se recuerda | equivalente | `test_panel_ui_controls::test_the_project_filters_the_whole_range_and_is_not_remembered`; `test_panel_ui_security::test_hostile_names_are_painted_as_text` |

## `tests/test_backend_view_shared.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_the_panel_serves_the_mod_block_once` | el bloque del mod pegado una vez en el HTML | se retira | el panel nuevo importa `common.js` al construir (`lib/backendState.ts`); no hay texto pegado |
| `test_panel_and_band_say_the_same` | panel y banda del mod dicen el mismo estado de backend | se retira | el panel importa `visibleState` del `common.js` del mod: hay una sola copia y nada que comparar; la conducta la fija Node `backendState.test.ts` «two failures in a row before saying it is down» |

## `tests/test_hooks_telemetry_api.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_counts_suggested_over_the_total` | cuenta sugeridos | se queda | test de la API; se queda |
| `test_an_old_event_without_the_suggested_field_counts_as_not_suggested` | evento viejo | se queda | test de la API; se queda |
| `test_without_events_the_rate_is_zero_and_nothing_blows_up` | sin eventos | se queda | test de la API; se queda |
| `test_groups_by_event_category_and_day` | agrupación | se queda | test de la API; se queda |
| `test_a_missing_category_is_not_lost_in_the_count` | sin categoría | se queda | test de la API; se queda |
| `test_the_lists_come_out_sorted_by_volume` | orden por volumen | se queda | test de la API; se queda |
| `test_without_the_variable_the_endpoint_says_so_instead_of_pretending_there_is_nothing` | telemetría apagada | se queda | test de la API; se queda |
| `test_with_the_variable_but_no_file_it_says_it_is_enabled` | activada sin fichero | se queda | test de la API; se queda |
| `test_reads_the_real_log` | lee el log | se queda | test de la API; se queda |
| `test_the_range_filters_as_in_the_rest_of_the_dashboard` | filtro de rango | se queda | test de la API; se queda |
| `test_a_corrupt_line_does_not_bring_the_endpoint_down` | línea corrupta | se queda | test de la API; se queda |
| `test_the_endpoint_returns_neither_commands_nor_prompts` | no devuelve contenido | se queda | test de la API; se queda |
| `test_the_log_category_is_escaped_before_rendering` | categoría del log escapada | equivalente | `test_panel_ui_security::test_hostile_names_are_painted_as_text`; `test_panel_frontend::test_the_data_is_painted_as_text` |
| `test_the_card_hides_when_there_is_no_telemetry` | sin telemetría el bloque se oculta | equivalente | `test_panel_ui_detail::test_hooks_hide_when_they_are_not_active` |
| `test_groups_the_reads_by_discard_reason` | motivos | se queda | test de la API; se queda |
| `test_groups_the_reads_by_extension` | extensiones | se queda | test de la API; se queda |
| `test_old_telemetry_does_not_get_a_made_up_reason` | sin motivo inventado | se queda | test de la API; se queda |
| `test_the_other_hooks_do_not_count_in_the_read_aim` | otros hooks no cuentan | se queda | test de la API; se queda |
| `test_mixed_telemetry_gives_the_same_split_as_the_new_one` | valores viejos y nuevos | se queda | test de la API; se queda |
| `test_the_reason_dictionary_gives_the_same_label_to_the_old_and_new_value` | misma etiqueta para valor viejo y nuevo | equivalente | Node `rows.test.ts` «labels: known values, old ones and unknown ones»; `test_panel_frontend::test_every_reason_a_hook_records_has_its_label` |

## `tests/test_dashboard_cost.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_the_race_is_closed_by_the_backfill` | relleno cierra la carrera (API) | se queda | no depende de la plantilla: se queda tal cual |
| `test_api_stats_carries_cost_quota_and_images` | claves de `/api/stats` | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_quota_does_not_depend_on_the_range` | cuota ajena al rango (API) | se queda | no depende de la plantilla: se queda tal cual |
| `test_an_old_point_expires_without_regenerating` | caducidad de puntos y su texto | se adapta | restaurado con sus aserciones de API (tras la revisión final); el texto de la razón: `test_panel_ui_dialogs::test_the_explanation_says_machine_values_in_words` |
| `test_warning_against_a_rejection` | aviso de rechazo y su texto | se adapta | restaurado con sus aserciones de API (estado calibrado y el campo `warning` de `/api/stats`, con gemelo sin rechazo); el texto en pantalla: `test_panel_ui_dialogs::test_the_explanation_says_machine_values_in_words` |
| `test_a_malformed_point_is_dropped_without_bringing_the_response_down` | punto roto (API) | se queda | no depende de la plantilla: se queda tal cual |
| `test_discard_reasons_are_said_in_words` | motivos de descarte en palabras | equivalente | `test_panel_ui_dialogs::test_the_explanation_says_machine_values_in_words` |
| `test_empty_home` | máquina sin datos: API y texto de cuota | se adapta | restaurado con sus aserciones de API; el texto de la cuota: Node `rows.test.ts` «cost, quota and spend never make a figure up». La orden `local-delegate recompute-cost` que pintaba el panel viejo ya no se comprueba: el catálogo del panel nuevo no la nombra |
| `test_the_dashboard_does_not_read_claude` | el panel no abre `~/.claude` | se queda | no depende de la plantilla: se queda tal cual |
| `test_api_stats_opens_no_sockets` | `/api/stats` sin red | se queda | no depende de la plantilla: se queda tal cual |
| `test_forbidden_phrases` | frases prohibidas en HTML, API, textos y mensajes | se adapta | restaurado sobre la página construida, `/api/stats`, los catálogos es y en y los tres mensajes a Claude |
| `test_cost_text_with_the_bar_and_the_fallback` | respaldo y supuestos del coste en palabras | equivalente | `test_panel_ui_dialogs::test_the_explanation_says_machine_values_in_words`; Node `rows.test.ts` «cost, quota and spend never make a figure up»; nota: las frases exactas de los supuestos ya no se fijan una a una |
| `test_families_are_said_in_words` | familias de tokenizador en palabras | equivalente | `test_panel_ui_dialogs::test_the_explanation_says_machine_values_in_words` |
| `test_a_row_without_saving_shows_no_dollars` | fila sin ahorro sin dólares | equivalente | `test_panel_ui_saving::test_cost_shows_the_two_figures_the_tokens_and_the_breakdown` |

## `tests/test_backend_kind_panel.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_backend_kind_follows_the_backend` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_stats_local_has_no_spend_block` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_stats_paid_reports_real_cost_and_table_price` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_spend_does_not_make_up_a_price` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_spend_ignores_garbage_costs` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_shipped_cloud_prices_table_loads` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_status_and_backend_carry_the_kind` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_paid_backend_never_asks_llamaswap_stats` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_local_backend_still_asks_llamaswap_stats` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_system_hides_vram_and_processes_for_paid` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_local_status_local_keeps_vram_and_has_no_spend` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_local_status_paid_shows_spend_and_no_vram` | API y `local_status` por tipo de backend | se queda | no depende de la plantilla: se queda tal cual |
| `test_panel_has_spend_card_and_every_key_in_both_languages` | bloque de gasto y sus textos en los dos idiomas | equivalente | `test_panel_ui_saving::test_spend_of_a_paid_backend`; `test_panel_frontend::test_every_text_asked_for_is_in_the_catalogue`; Node `format.test.ts` «both catalogues have the same keys» |

## `tests/test_panel_xss_ui.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_a_hostile_log_line_is_text_not_code` | línea hostil como texto, con y sin CSP, dos temas | equivalente | `test_panel_ui_security::test_hostile_names_are_painted_as_text`; `test_panel_ui_security::test_the_policy_blocks_nothing_of_the_panel_and_does_block_an_inline_handler`; nota: el nuevo no repite la variante con la CSP desactivada; la de CSP puesta cubre `img` y violaciones |

## `tests/test_panel_escaping.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_the_guard_sees_the_templates` | la guarda encuentra las plantillas del HTML viejo | se retira | no hay plantillas HTML en el front nuevo |
| `test_the_guard_flags_a_raw_field` | control de la guarda de plantillas | se retira | igual: la guarda nueva es `test_panel_frontend::test_the_data_is_painted_as_text` |
| `test_every_record_field_in_a_template_is_escaped` | ningún campo sin escapar | equivalente | `test_panel_frontend::test_the_data_is_painted_as_text`; `test_panel_ui_security::test_hostile_names_are_painted_as_text` |
| `test_the_panel_is_served_with_a_policy_that_lets_its_own_scripts_run` | CSP que deja correr lo propio | equivalente | `test_panel_serving::test_the_headers_of_the_page`; `test_panel_frontend::test_the_page_obeys_its_content_policy`; `test_panel_ui_security::test_the_policy_blocks_nothing_of_the_panel_and_does_block_an_inline_handler` |

## `tests/test_dashboard_states.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_two_failures_before_down` | dos fallos antes de «caído» | equivalente | Node `backendState.test.ts` «two failures in a row before saying it is down»; `test_panel_ui_states::test_a_backend_that_stays_down_is_said_and_comes_back` |
| `test_the_rows_withstand_the_first_failure` | las filas aguantan el primer fallo | equivalente | Node `backendState.test.ts` «the rows stand the first failure and go dim at the second» |
| `test_the_badge_states_the_cause` | la insignia dice la causa | equivalente | Node `backendState.test.ts` «the badge says the cause»; `test_panel_ui_states::test_a_backend_that_rejects_the_credential_is_not_a_backend_down` |
| `test_the_badge_understands_the_old_cause_value` | causa con valor viejo | equivalente | Node `rows.test.ts` «labels: known values, old ones and unknown ones»; Node `accounting.test.ts` «affinity is not a fallback, and old causes are translated» |
| `test_the_badge_warns_about_the_last_probe_while_still_saying_connected` | «conectado» con aviso del último sondeo | equivalente | Node `backendState.test.ts` «the badge says the cause» |
| `test_model_state_one_row_per_rule` | estado de modelo, una regla por fila | equivalente | Node `backendState.test.ts` «model state: one rule per row, the first that fits»; Node `backendState.test.ts` «local wait: any reason counts, but only if every call waits» |
| `test_the_local_wait_is_an_extension_point` | motivo de espera desconocido | equivalente | Node `backendState.test.ts` «model state: one rule per row, the first that fits»; Node `backendState.test.ts` «local wait: any reason counts, but only if every call waits» |
| `test_the_local_wait_requires_every_call` | espera local solo si todas esperan | equivalente | Node `backendState.test.ts` «local wait: any reason counts, but only if every call waits» |
| `test_waiting_for_turn_does_not_assert_the_cause` | el `title` lista lo que corre | equivalente | Node `backendState.test.ts` «waiting for a turn lists what is running, in words» |
| `test_scenario_loading_turn_and_own_queue` | escenario cargando, turno y cola propia | equivalente | Node `backendState.test.ts` «model state: one rule per row, the first that fits»; Node `backendState.test.ts` «waiting for a turn lists what is running, in words» |
| `test_model_order_with_and_without_connection` | orden de modelos | equivalente | Node `backendState.test.ts` «models go by role and then by id, with and without connection»; `test_panel_ui_now::test_roles_follow_the_aliases_of_the_backend` |
| `test_status_chip_accepts_any_value` | el chip de estado acepta cualquier valor | equivalente | Node `backendState.test.ts` «the status chip accepts any value» |
| `test_the_llama_swap_version_is_blamed_only_on_a_404` | la versión de llama-swap solo ante 404 | equivalente | Node `rows.test.ts` «llama-swap's version is only blamed for a 404» |
| `test_system_panel_rows` | Sistema dice lo que no mide | equivalente | Node `rows.test.ts` «the system says what it does not measure»; `test_panel_ui_now::test_a_remote_backend_links_its_panel_and_lists_no_local_processes` |
| `test_pollInflight_does_not_stack` | los sondeos no se apilan | equivalente | Node `scheduler.test.ts` «asking again joins the request in flight» |
| `test_pollInflight_chains_after_finishing` | el sondeo se encadena al terminar | equivalente | Node `scheduler.test.ts` «the next turn starts its cadence after the last one ends» |
| `test_a_slow_backend_does_not_freeze_in_progress` | un backend lento no congela «En curso» | equivalente | Node `scheduler.test.ts` «a slow task does not hold the others» |
| `test_on_reconnect_everything_is_refreshed` | al reconectar se refresca | equivalente | `test_panel_ui_states::test_a_backend_that_stays_down_is_said_and_comes_back` |
| `test_last_delegation_when_nothing_runs` | última delegación con nada en curso | equivalente | `test_panel_ui_now::test_with_nothing_running_it_says_so_and_keeps_the_last_delegation`; `test_panel_ui_states::test_the_age_of_the_last_delegation_grows_without_new_data` |
| `test_the_js_does_not_word_the_cause_labels` | el JS no tiene copia de las etiquetas de causa | se retira | guarda sobre el texto del HTML viejo; el nuevo pinta `label`/`detail` del daemon (comprobado en `test_a_backend_that_rejects_the_credential_is_not_a_backend_down` para el detalle) y la guardia de textos cubre literales |
| `test_turn_wait_shown_in_panel_as_local_wait` | espera de turno de punta a punta como espera local | equivalente | `test_panel_ui_states::test_a_turn_wait_of_the_real_daemon_shows_as_a_local_wait` |
| `test_in_progress_shows_turn_wait` | «En curso» dice la espera de turno | equivalente | Node `rows.test.ts` «in progress: what waits, for how long and why» |
| `test_slow_mark_uses_the_panel_number_format` | marca «lento ×0,37» | equivalente | `test_panel_ui_detail::test_the_marks_of_a_row` |
| `test_wait_and_inference_shown_apart` | espera e inferencia por separado | equivalente | `test_panel_ui_detail::test_the_marks_of_a_row`; Node `rows.test.ts` «activity marks» |
| `test_activity_row_shows_wait_inference_and_slow_mark` | fila lenta con reparto y marca | equivalente | `test_panel_ui_detail::test_the_marks_of_a_row` |
| `test_activity_row_affinity_has_no_fallback_chip` | la afinidad no es un salto | equivalente | Node `rows.test.ts` «activity marks» |
| `test_activity_reasoning_chip` | marca de razonamiento | equivalente | Node `rows.test.ts` «activity marks» |
| `test_activity_params_chip` | marca de parámetros | equivalente | Node `rows.test.ts` «activity marks» |
| `test_activity_params_rejected_chip` | marca de parámetros rechazados | equivalente | Node `rows.test.ts` «activity marks» |
| `test_activity_old_event_unchanged` | evento viejo sin marcas | equivalente | Node `rows.test.ts` «activity marks» |
| `test_event_dialog_rows_without_empty` | diálogo sin filas vacías | equivalente | Node `rows.test.ts` «the detail only has rows for what the event has»; `test_panel_ui_detail::test_the_detail_of_a_delegation_opens_with_enter_and_has_no_empty_rows` |
| `test_event_dialog_shows_booleans_as_on_off` | booleanos como on/off | equivalente | `test_panel_ui_detail::test_the_detail_of_a_delegation_opens_with_enter_and_has_no_empty_rows` |
| `test_mod_calls_shown_apart` | llamadas del mod aparte | equivalente | `test_panel_ui_detail::test_who_delegated_lists_each_client_with_its_figures` |
| `test_activity_chip_shows_pieces_and_extra_calls` | marca de trozos y llamadas extra | equivalente | `test_panel_ui_detail::test_the_marks_of_a_row`; Node `rows.test.ts` «activity marks» |
| `test_event_dialog_rows_for_pieces_and_calls` | filas de trozos y llamadas | equivalente | Node `rows.test.ts` «the detail only has rows for what the event has» |
| `test_in_progress_shows_the_phase` | fase de una llamada troceada | equivalente | Node `rows.test.ts` «in progress: the phase of a chunked call and its sheets»; `test_panel_ui_now::test_calls_are_grouped_by_state_with_their_wait_piece_host_and_job` |
| `test_in_progress_shows_the_parts_of_a_split_chunk` | partes de un trozo dividido | equivalente | `test_panel_ui_now::test_calls_are_grouped_by_state_with_their_wait_piece_host_and_job`; Node `rows.test.ts` «in progress: the phase of a chunked call and its sheets» |
| `test_in_progress_parts_are_escaped` | partes hostiles como texto | equivalente | `test_panel_ui_security::test_hostile_names_are_painted_as_text`; `test_panel_frontend::test_the_data_is_painted_as_text` |
| `test_a_model_without_a_role_gets_the_none_label` | «sin rol» | equivalente | Node `backendState.test.ts` «roles: main, fallback, none, and nothing without a catalogue»; `test_panel_ui_now::test_the_backend_says_its_state_origin_version_and_models` |
| `test_the_none_label_in_english` | «sin rol» en inglés | equivalente | Node `backendState.test.ts` «roles: main, fallback, none, and nothing without a catalogue»; `test_panel_ui_now::test_the_backend_says_its_state_origin_version_and_models` |
| `test_the_none_label_is_dimmed` | color atenuado de «sin rol» | se retira | detalle de CSS del marcado viejo; el chip lleva `data-kind=none` y el contraste se mide en `layout` |
| `test_a_latest_tag_keeps_its_role` | la etiqueta `:latest` conserva su rol | equivalente | Node `backendState.test.ts` «roles: main, fallback, none, and nothing without a catalogue»; `test_panel_ui_now::test_the_backend_says_its_state_origin_version_and_models` |
| `test_without_the_catalog_no_row_says_none` | sin catálogo nadie dice «sin rol» | equivalente | Node `backendState.test.ts` «roles: main, fallback, none, and nothing without a catalogue»; `test_panel_ui_now::test_the_backend_says_its_state_origin_version_and_models` |
| `test_a_fallback_model_is_labelled_as_such_not_as_none` | modelo de respaldo rotulado | equivalente | Node `backendState.test.ts` «roles: main, fallback, none, and nothing without a catalogue»; `test_panel_ui_now::test_the_backend_says_its_state_origin_version_and_models` |

## `tests/test_dashboard_js.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_today_starts_at_YOUR_midnight_not_at_UTC` | «hoy» desde tu medianoche | equivalente | Node `range.test.ts` «today starts at YOUR midnight»; `test_panel_ui_controls::test_each_preset_asks_the_three_routes_for_the_same_local_range` |
| `test_day_presets_include_today` | 7 y 30 días incluyen hoy | equivalente | Node `range.test.ts` «7 and 30 days include today»; `test_panel_ui_controls::test_each_preset_asks_the_three_routes_for_the_same_local_range` |
| `test_the_previous_month_goes_from_day_1_to_day_1` | mes anterior | equivalente | Node `range.test.ts` «the previous month goes from day 1 to day 1, also in January»; `test_panel_ui_controls::test_each_preset_asks_the_three_routes_for_the_same_local_range` |
| `test_the_custom_range_covers_the_whole_last_day` | el último día entero | equivalente | Node `range.test.ts` «the custom range covers the whole last day, and half a range is allowed»; `test_panel_ui_controls::test_the_custom_range_shows_two_dates_and_asks_for_the_whole_last_day` |
| `test_an_unknown_preset_does_not_make_up_a_range` | preset desconocido sin rango | equivalente | Node `range.test.ts` «an unknown preset makes nothing up» |
| `test_the_day_key_is_local_and_not_utc` | el día es local | equivalente | `test_metrics_series::test_the_day_is_the_local_one` (ahora agrupa el servidor) |
| `test_byDay_groups_by_local_day_in_order` | agrupación por día en orden | equivalente | `test_metrics_series::test_the_day_is_the_local_one`; Node `range.test.ts` «days without delegations are zeros, not a gap»; `test_panel_ui_series::test_every_chart_adds_up_to_the_totals_of_the_range` |
| `test_byDay_ignores_an_unreadable_ts_instead_of_blowing_up` | una fecha corrupta no deja el gráfico en blanco | se retira | `byDay` ya no existe; las filas sin fecha legible las descarta `_load` antes de agregar (no hay test nuevo específico) |
| `test_agg_sums_by_key_and_sorts_descending` | suma y orden (ahora agrega el servidor) | equivalente | `test_metrics_series::test_the_series_cover_more_rows_than_the_events_endpoint`; `test_panel_ui_series::test_every_chart_adds_up_to_the_totals_of_the_range` |
| `test_agg_drops_zero_categories` | categorías a cero fuera (ahora agrega el servidor) | equivalente | `test_metrics_series::test_the_series_cover_more_rows_than_the_events_endpoint`; `test_panel_ui_series::test_every_chart_adds_up_to_the_totals_of_the_range` |
| `test_agg_with_negatives_keeps_tools_below_zero` | netos negativos (ahora agrega el servidor) | equivalente | `test_metrics_series::test_the_series_cover_more_rows_than_the_events_endpoint`; `test_panel_ui_series::test_every_chart_adds_up_to_the_totals_of_the_range` |
| `test_the_sparkline_accepts_negatives` | el eje de la línea admite negativos | se retira | opción de Chart.js (`suggestedMin`, no `min`); sin test propio, queda para la revisión visual |
| `test_acct_converts_only_with_claudeTokens` | la conversión a tokens de Claude | equivalente | Node `accounting.test.ts` «saved and returned go through the resolved density, rounded down»; `test_panel_frontend::test_the_detail_of_a_delegation_counts_like_the_server` |
| `test_fmtAgo_changes_unit_at_the_boundaries` | fronteras de «hace» | equivalente | Node `format.test.ts` «ago changes unit at the exact boundaries» |
| `test_F_groups_thousands_from_four_digits` | millares desde cuatro cifras | equivalente | Node `format.test.ts` «thousands are grouped from four digits, with each language's marks» |
| `test_F_groups_even_if_the_browser_lacks_Intl_v3` | millares sin Intl v3 | equivalente | Node `format.test.ts` «thousands are grouped from four digits, with each language's marks» |
| `test_decimals_with_comma_and_latency_in_seconds` | coma decimal y latencia | equivalente | Node `format.test.ts` «durations round in the unit they show, and that picks the tier»; `test_panel_ui_saving::test_the_figures_of_the_range` |
| `test_plural_without_parentheses` | plurales | equivalente | Node `format.test.ts` «plurals agree in both languages» |
| `test_plural_in_english_uses_the_english_forms_and_separators` | plurales en inglés | equivalente | Node `format.test.ts` «plurals agree in both languages» |
| `test_fmtSec_uses_minutes_and_hours_with_exact_rounding` | minutos y horas | equivalente | Node `format.test.ts` «durations round in the unit they show, and that picks the tier» |
| `test_latency_card_keeps_exact_seconds_in_title` | segundos exactos en el `title` | equivalente | `test_panel_ui_saving::test_the_figures_of_the_range` |
| `test_only_the_exact_formatter_converts_milliseconds_to_seconds` | nadie formatea duraciones por su cuenta | se retira | guarda sobre el texto del HTML viejo; el nuevo tiene un solo módulo `format.ts` |
| `test_no_plurals_with_parentheses_or_toFixed_remain` | sin `(s)` ni `toFixed` | se retira | guarda sobre el HTML viejo; los textos salen del catálogo y los plurales tienen test Node |
| `test_tests_text_says_how_many_rows_are_left_out` | filas de prueba excluidas | equivalente | Node `rows.test.ts` «the tests dialog»; `test_panel_ui_dialogs::test_the_tests_explanation_counts_what_is_left_out` |
| `test_tests_text_without_tests_and_with_tests_included` | sin pruebas y con pruebas | equivalente | Node `rows.test.ts` «the tests dialog»; `test_panel_ui_dialogs::test_the_tests_explanation_counts_what_is_left_out` |
| `test_tests_text_names_the_open_window_with_its_command` | ventana abierta | equivalente | Node `rows.test.ts` «the tests dialog»; `test_panel_ui_dialogs::test_the_tests_explanation_counts_what_is_left_out` |
| `test_build_query_carries_the_range_and_the_switch` | rango e interruptor en la consulta | equivalente | Node `range.test.ts` «one query for the three requests»; `test_panel_ui_controls::test_the_tests_switch_is_sent_and_remembered` |
| `test_the_three_requests_carry_the_same_query` | las tres peticiones iguales | equivalente | `test_panel_ui_controls::test_each_preset_asks_the_three_routes_for_the_same_local_range`; `test_panel_ui_controls::test_the_tests_switch_is_sent_and_remembered` |
| `test_pick_lang_follows_the_saved_choice_and_then_the_browser` | idioma guardado o del navegador | equivalente | Node `format.test.ts` «the language is the saved one, then the browser's»; `test_panel_ui_controls::test_the_first_paint_follows_the_browser_language` |
| `test_t_interpolates_and_falls_back_to_spanish_then_to_the_key` | interpolación y respaldo | equivalente | Node `format.test.ts` «a text falls back to Spanish and then to its key, and fills its blanks» |
| `test_the_compact_figure_speaks_the_panel_language` | cifra compacta por idioma | equivalente | Node `format.test.ts` «the short figure speaks the panel's language» |
| `test_the_theme_follows_the_system_until_there_is_a_saved_choice` | regla del tema | equivalente | Node `format.test.ts` «the theme follows the system until there is a saved choice»; `test_panel_ui_controls::test_without_a_choice_the_theme_follows_the_system` |
| `test_the_theme_is_set_in_the_head_before_painting` | tema fijado antes de pintar | equivalente | `test_panel_frontend::test_the_page_obeys_its_content_policy`; `test_panel_serving::test_the_headers_of_the_page`; nota: que el script vaya en `<head>` antes del CSS no tiene aserción explícita |

## `tests/test_density.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_without_density_both_give_zero` | sin densidad, cero en Python y JS | equivalente | Node `accounting.test.ts` «without density both are zero»; `test_panel_frontend::test_the_detail_of_a_delegation_counts_like_the_server` |
| `test_the_same_py_with_haiku_gives_fewer_tokens` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_tool_wins_over_the_extension` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_returned_and_output_columns` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_fallback_by_variable` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_fallback_variable_is_read_through_the_registered_door` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_family_marks` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_an_image_does_not_subtract_from_the_net` | una imagen no resta del neto | equivalente | Node `accounting.test.ts` «an image does not subtract from the net»; `test_panel_frontend::test_the_detail_of_a_delegation_counts_like_the_server` |
| `test_the_merge_respects_the_order` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_merge_does_not_touch_the_cache` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_brackets` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_no_chars_per_token_in_the_conversion` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_tagline_uses_claude_tokens` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_output_receipt_uses_claude_tokens` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_extract_approx_tokens_are_claudes` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_tagline_uses_the_note_model_if_already_present` | densidad y conversión en Python | se queda | no depende de la plantilla: se queda tal cual |

## `tests/test_panel_hooks_mod_defects.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_a_non_ascii_credential_is_refused_without_raising` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_gate_answers_401_to_non_ascii_credentials` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | restaurado tras la revisión final: se había borrado con la plantilla y no dependía de ella |
| `test_identity_proof_is_the_hmac_of_the_nonce_and_never_the_token` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_identity_rejects_a_nonce_that_is_not_16_to_64_lowercase_hex` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_identity_without_a_token_has_nothing_to_prove` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_port_gate_lets_only_the_identity_route_through_without_the_token` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_panel_origins_are_accepted` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_other_origins_are_refused` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_watch_without_origin_still_works_for_the_cli` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_watch_with_a_session_cookie_needs_a_panel_origin` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_a_local_origin_may_use_the_port_of_the_host_header` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_cookie_docstring_says_what_the_cookie_does` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_record_read_band_follows_the_request_environment_not_the_daemons` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_record_env_carries_the_strong_threshold` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_hook_steps_aside_only_for_a_mod_that_is_switched_on` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_dashboard_accounting_does_not_add_text_as_text` | la contabilidad no concatena texto | equivalente | Node `accounting.test.ts` «text that is not a number is not added as text» |
| `test_mod_write_guard_normalizes_the_path` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_mod_and_classifier_agree_on_exactly_8_kb` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_mod_heartbeat_is_refreshed_when_it_is_an_hour_old` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_commit_without_a_data_folder_touches_nothing` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_token_is_never_sent_to_a_daemon_that_cannot_prove_it` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_token_is_sent_to_a_daemon_that_proves_it` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_proof_is_remembered_briefly_and_asked_again_with_a_new_nonce` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_without_a_token_nothing_is_proved_and_nothing_is_sent` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_a_path_that_is_not_the_daemons_sends_nothing` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_a_daemon_that_never_answers_does_not_hold_the_mod` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |
| `test_status_band_and_the_retry_queue_have_a_limit` | puerta del puerto, identidad, orígenes, hooks o mod | se queda | no depende de la plantilla: se queda tal cual |

## `tests/test_panel_role_aliases.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_status_catalog_names_the_real_id_and_aliases_of_each_role` | catálogo de `/api/status` con alias | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_vision_model_shows_its_role_when_the_role_is_an_alias` | rol de un alias (ejecuta el JS viejo) | equivalente | `test_panel_ui_now::test_roles_follow_the_aliases_of_the_backend`; nota: el nuevo usa un catálogo fijo, no el `swap_config` real |
| `test_one_model_in_two_roles_shows_both` | dos roles en un modelo (ejecuta el JS viejo) | equivalente | `test_panel_ui_now::test_roles_follow_the_aliases_of_the_backend`; nota: el nuevo usa un catálogo fijo, no el `swap_config` real |
| `test_only_the_models_no_role_points_to_say_none` | solo los sin rol dicen «sin rol» (ejecuta el JS viejo) | equivalente | `test_panel_ui_now::test_roles_follow_the_aliases_of_the_backend`; nota: el nuevo usa un catálogo fijo, no el `swap_config` real |
| `test_sort_models_does_not_add_a_row_for_the_alias` | el alias no añade fila (ejecuta el JS viejo) | equivalente | `test_panel_ui_now::test_roles_follow_the_aliases_of_the_backend`; nota: el nuevo usa un catálogo fijo, no el `swap_config` real |

## `tests/test_smoke.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_eleven_tools_registered` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_skill_table_cannot_lie_about_the_tools` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_config_defaults` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_backend_auth_headers` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_config_defaults_without_user_environment` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_allowed_models_derived_from_roles` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_dashboard_html_present` | hay un HTML de panel con script | equivalente | `test_panel_serving::test_the_page_carries_the_boot_data`; `test_panel_frontend::test_the_daemon_serves_the_built_page_and_all_it_links` |
| `test_main_dispatches_known_cli_subcommand` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_help_prints_the_help_and_does_not_start_the_server` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_version_prints_the_version_and_does_not_start_the_server` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_unknown_subcommand_fails_instead_of_hanging` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_without_arguments_it_still_starts_the_mcp_server` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_terminal_warning_only_shows_with_tty_and_on_stderr` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_warning_does_not_blow_up_with_an_odd_stdin` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_subcommands_are_defined_only_once` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_version_module_imports_nothing_from_the_package` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_three_version_channels_agree` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_server_does_not_know_the_CLI` | humo de tools, config y CLI | se queda | no depende de la plantilla: se queda tal cual |

## `tests/test_failure_captures.py`

| Test | Qué fijaba | Estado | Equivalente o motivo |
|---|---|---|---|
| `test_every_capture_carries_version_and_expected_class` | clasificación de fallos del backend (no es del panel) | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_model_that_cannot_be_loaded_is_capacity` | clasificación de fallos del backend (no es del panel) | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_timeout_during_loading_is_capacity` | clasificación de fallos del backend (no es del panel) | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_same_timeout_with_the_model_already_loaded_would_be_a_read_timeout` | clasificación de fallos del backend (no es del panel) | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_request_during_loading_ends_well_and_is_not_a_failure` | clasificación de fallos del backend (no es del panel) | se queda | no depende de la plantilla: se queda tal cual |
| `test_the_oom_without_profile_did_not_reach_timeout_and_stays_uncaptured` | clasificación de fallos del backend (no es del panel) | se queda | no depende de la plantilla: se queda tal cual |
| `test_reasoning_that_exhausts_max_tokens_is_configuration` | clasificación de fallos del backend (no es del panel) | se queda | no depende de la plantilla: se queda tal cual |
| `test_a_llama_swap_500_that_is_not_about_loading_is_still_the_models` | clasificación de fallos del backend (no es del panel) | se queda | no depende de la plantilla: se queda tal cual |
| `test_no_capture_carries_paths_or_credentials` | clasificación de fallos del backend (no es del panel) | se queda | no depende de la plantilla: se queda tal cual |

## Tests añadidos tras la revisión de diseño

No sustituyen a ningún test viejo (el recuento de abajo no cambia): fijan lo que cambió con los 15 arreglos.

| Test nuevo | Qué fija |
|---|---|
| `test_panel_ui_now::test_the_header_speaks_of_activity_while_the_backend_is_well` y su gemelo `…_does_not_say_activity_over_a_backend_that_fails` | indicador de arriba según el backend, con su tono |
| `test_panel_ui_now::test_with_the_daemon_gone_the_last_known_is_marked_old` | datos marcados como viejos y «último dato» |
| `test_panel_ui_now::test_memory_speaks_only_when_it_is_a_problem` | umbrales de VRAM y RAM, con su palabra |
| `test_panel_ui_detail::test_a_failed_delegation_says_why_on_the_row_and_in_its_detail` y `…_that_went_well_has_no_cause_and_no_error` | causa y texto del error, como texto |
| `test_panel_ui_detail::test_the_detail_of_a_split_delegation_draws_one_sheet_per_piece` y `…_in_one_piece_has_no_sheets` | una hoja por trozo |
| `test_panel_ui_detail::test_an_empty_range_offers_the_whole_history` (gemelo: `test_panel_ui_states::test_without_any_data_every_section_says_so`) | rango vacío frente a registro vacío |
| `test_panel_ui_saving::test_the_cost_breakdown_folds_only_past_six_rows` | 5 filas más «Otras (n)» y tabla completa en el diálogo |
| `test_panel_ui_saving::test_a_paid_backend_puts_the_spend_first_and_does_not_speak_of_local_work` | orden y rótulos con backend de pago |
| `test_panel_ui_layout::test_the_navigation_reaches_every_section_in_order` | navegación en móvil y escritorio (renombrado en la 0.58.1: cinco secciones) |
| `test_panel_ui_layout::test_the_stuck_navigation_keeps_its_whole_links_on_screen` | Pasa desde `bde0be30`: la cabecera se pega 56 px por encima del borde y los enlaces quedan enteros |
| `test_panel_ui_states::test_with_reduced_motion_nothing_moves_and_everything_is_there` | movimiento reducido (REQ-007 del cambio) |

Las notas de cobertura parcial de las tablas de arriba (neto por cliente, respaldo al hash, frases exactas
de los supuestos, variante sin CSP, orden del script en `<head>`, `swap_config` real) siguen igual: ninguno
de estos tests las toca.

## Tests borrados que no estaban en esta tabla

Los halló la revisión final al comparar por programa los nombres de `d572db82` con los de hoy.

| Test viejo | Fichero | Resultado | Equivalente o motivo |
|---|---|---|---|
| `test_dashboard_identifies_shared_mcp_daemon` | `test_metrics` | equivalente | `test_panel_ui_now::test_the_system_shows_memory_gpu_and_processes` |
| `test_dashboard_computes_ranges_in_local_time` | `test_metrics` | equivalente | Node `range.test.ts`; `test_panel_ui_controls::test_each_preset_asks_the_three_routes_for_the_same_local_range` |
| `test_empty_states_use_the_dashboard_typography` | `test_metrics` | retirado | regla `.empty` de la plantilla vieja, que mezclaba varias familias; el panel nuevo lleva una sola |
| `test_web_fonts_can_be_disabled_for_zero_third_party_requests` | `test_metrics` | retirado | ya no hay tipografías remotas ni variable; lo cubren `test_panel_frontend::test_the_page_asks_nobody_else` y `test_doctor_retired_names::test_the_retired_web_fonts_variable_is_announced` |
| `test_dashboard_survives_without_chart_js` | `test_metrics` | equivalente | `test_panel_ui_states::test_without_chart_js_the_panel_goes_on` |
| `test_the_js_uses_a_single_failure_predicate` | `test_metrics` | restaurado | `test_panel_frontend::test_the_js_uses_a_single_failure_predicate` y las filas `ok: null` y `ok: 0` de la paridad |
| `test_dashboard_requests_the_kpis_from_the_server` | `test_metrics` | equivalente | `test_panel_ui_saving::test_the_figures_of_the_range` |
| `test_acct_parity_between_python_and_the_dashboard_js` | `test_metrics` | equivalente | `test_panel_frontend::test_the_detail_of_a_delegation_counts_like_the_server`, ampliado con las variantes de densidad |
| `test_the_js_follows_python` | `test_metrics` | equivalente | Node `accounting.test.ts` «saved and returned go through the resolved density»; la paridad ampliada |
| `test_the_dashboard_marks_the_operations_with_fallback` | `test_metrics` | equivalente | Node `rows.test.ts` «activity marks»; `test_panel_ui_detail::test_the_marks_of_a_row` |
| `test_the_page_carries_both_catalogs_without_closing_its_script` | `test_metrics` | equivalente | `test_panel_serving::test_the_page_carries_the_boot_data` y `::test_a_closing_tag_inside_a_text_does_not_break_the_page` |
| `test_panel_splits_processing_from_queued` | `test_inflight_state` | equivalente | `test_panel_ui_now::test_calls_are_grouped_by_state_with_their_wait_piece_host_and_job` |
| `test_panel_without_state_keeps_one_list` | `test_inflight_state` | restaurado | `test_panel_ui_now::test_calls_without_a_state_keep_one_list` |
| `test_panel_shows_the_host_only_when_it_comes` | `test_inflight_state` | restaurado | Node `rows.test.ts` «in progress: the machine shows only when the call says one» |
| `test_panel_queued_chunk_says_it_waits` | `test_inflight_state` | restaurado | Node `rows.test.ts` «in progress: what waits, for how long and why» y «what a queued row says in each case» (combinar) |
| `test_panel_queued_row_title_says_why` | `test_inflight_state` | restaurado | Node `rows.test.ts` «in progress: what a queued row says in each case» |
| `test_panel_queued_row_shows_the_wait` | `test_inflight_state` | restaurado | Node `rows.test.ts` «in progress: what a queued row says in each case» |
| `test_panel_queued_titles_are_escaped` | `test_inflight_state` | equivalente | `test_panel_ui_security::test_hostile_names_are_painted_as_text`; `test_panel_frontend::test_the_data_is_painted_as_text` |
| `test_the_panel_stays_pending_until_its_scanner_exists` | `test_no_uncatalogued_text` | retirado | regla de transición de la lista de pendientes, ya cerrada para `panel` |
| `test_panel_text_outside_the_catalog_is_caught` | `test_no_uncatalogued_text` | restaurado | `test_panel_frontend::test_a_literal_text_in_a_module_is_caught` y `::test_a_literal_attribute_is_caught` |
| `test_panel_machine_text_and_keys_are_not_caught` | `test_no_uncatalogued_text` | restaurado | `test_panel_frontend::test_machine_text_and_keys_in_a_module_are_not_caught` y `::test_keys_and_values_from_code_are_not_literal_attributes` |
| `test_the_real_panel_with_one_word_left_untranslated_is_caught` | `test_no_uncatalogued_text` | restaurado | `test_panel_frontend::test_a_real_module_with_one_word_left_untranslated_is_caught` |
| `test_the_panel_template_is_scanned_through_scan_source` | `test_no_uncatalogued_text` | retirado | ya no hay plantilla dentro de `metrics.py`; las fuentes las recorre `test_panel_frontend` |
| `test_without_the_folder_the_old_panel_is_served` | `test_panel_serving` | equivalente | `test_panel_serving::test_without_the_folder_the_root_says_how_to_build_it` (ya no hay panel viejo que servir) |
| `test_a_wrong_build_serves_the_old_panel` | `test_panel_serving` | equivalente | `test_panel_serving::test_a_wrong_build_is_not_served` |
| `test_the_variable_forces_the_old_panel` | `test_panel_serving` | retirado | `LOCAL_DELEGATE_PANEL` y el panel viejo ya no existen |
| `test_source_model_in_the_panel` | `test_code_role_inkling` | restaurado | Node `rows.test.ts` «the detail says where each parameter came from» |
| `test_the_card_shows_the_codex_column_only_when_there_is_one` | `test_codex_attribution` | restaurado | `test_panel_ui_detail::test_the_card_shows_the_codex_column_only_when_there_is_one` |
| `test_js_tokenizer_finds_the_five_panel_control_names` | `test_detect_spanish_names` | equivalente | `test_detect_spanish_names::test_the_panel_sources_are_scanned` |

Son 29: 11 restaurados, 13 con equivalente y 5 retirados.

## Recuento

- Tests revisados: 294 (265 de las tablas de arriba y 29 que faltaban en ellas).
- Con equivalente: 148.
- Se retiran: 29.
- Se quedan tal cual (no dependen de la plantilla): 102.
- Adaptados y restaurados: 15 (4 de las tablas, con sus aserciones de API, y 11 de los 29).

### Ficheros sin ningún test vivo (candidatos a borrarse enteros)

- `tests/test_dashboard_ui.py`
- `tests/test_dashboard_project_filter.py`
- `tests/test_panel_xss_ui.py`
- `tests/test_panel_escaping.py`
- `tests/test_dashboard_states.py`
- `tests/test_dashboard_js.py`
- `tests/test_backend_view_shared.py`

Antes de borrarlos: otros módulos importan de ellos (`test_dashboard_project_filter`, `test_backend_view_shared`, `test_dashboard_cost`, `test_panel_role_aliases` usan `_run`, `_extract`, `_globals` o `i18n_prelude` de `test_dashboard_js` y `test_dashboard_states`).

### Ficheros con tests que se quedan

- `tests/test_hooks_telemetry_api.py` (quedan 17, salen 3): `test_counts_suggested_over_the_total`, `test_an_old_event_without_the_suggested_field_counts_as_not_suggested`, `test_without_events_the_rate_is_zero_and_nothing_blows_up`, `test_groups_by_event_category_and_day`, `test_a_missing_category_is_not_lost_in_the_count`, `test_the_lists_come_out_sorted_by_volume`, `test_without_the_variable_the_endpoint_says_so_instead_of_pretending_there_is_nothing`, `test_with_the_variable_but_no_file_it_says_it_is_enabled`, `test_reads_the_real_log`, `test_the_range_filters_as_in_the_rest_of_the_dashboard`, `test_a_corrupt_line_does_not_bring_the_endpoint_down`, `test_the_endpoint_returns_neither_commands_nor_prompts`, `test_groups_the_reads_by_discard_reason`, `test_groups_the_reads_by_extension`, `test_old_telemetry_does_not_get_a_made_up_reason`, `test_the_other_hooks_do_not_count_in_the_read_aim`, `test_mixed_telemetry_gives_the_same_split_as_the_new_one`
- `tests/test_dashboard_cost.py` (quedan 10, salen 4): `test_the_race_is_closed_by_the_backfill`, `test_api_stats_carries_cost_quota_and_images`, `test_the_quota_does_not_depend_on_the_range`, `test_an_old_point_expires_without_regenerating` (adaptar), `test_warning_against_a_rejection` (adaptar), `test_a_malformed_point_is_dropped_without_bringing_the_response_down`, `test_empty_home` (adaptar), `test_the_dashboard_does_not_read_claude`, `test_api_stats_opens_no_sockets`, `test_forbidden_phrases` (adaptar)
- `tests/test_backend_kind_panel.py` (quedan 12, salen 1): `test_backend_kind_follows_the_backend`, `test_stats_local_has_no_spend_block`, `test_stats_paid_reports_real_cost_and_table_price`, `test_spend_does_not_make_up_a_price`, `test_spend_ignores_garbage_costs`, `test_shipped_cloud_prices_table_loads`, `test_status_and_backend_carry_the_kind`, `test_paid_backend_never_asks_llamaswap_stats`, `test_local_backend_still_asks_llamaswap_stats`, `test_system_hides_vram_and_processes_for_paid`, `test_local_status_local_keeps_vram_and_has_no_spend`, `test_local_status_paid_shows_spend_and_no_vram`
- `tests/test_density.py` (quedan 14, salen 2): `test_the_same_py_with_haiku_gives_fewer_tokens`, `test_the_tool_wins_over_the_extension`, `test_the_returned_and_output_columns`, `test_fallback_by_variable`, `test_the_fallback_variable_is_read_through_the_registered_door`, `test_family_marks`, `test_the_merge_respects_the_order`, `test_the_merge_does_not_touch_the_cache`, `test_brackets`, `test_no_chars_per_token_in_the_conversion`, `test_the_tagline_uses_claude_tokens`, `test_the_output_receipt_uses_claude_tokens`, `test_extract_approx_tokens_are_claudes`, `test_the_tagline_uses_the_note_model_if_already_present`
- `tests/test_panel_hooks_mod_defects.py` (quedan 26, salen 1): `test_a_non_ascii_credential_is_refused_without_raising`, `test_the_gate_answers_401_to_non_ascii_credentials`, `test_identity_proof_is_the_hmac_of_the_nonce_and_never_the_token`, `test_identity_rejects_a_nonce_that_is_not_16_to_64_lowercase_hex`, `test_identity_without_a_token_has_nothing_to_prove`, `test_the_port_gate_lets_only_the_identity_route_through_without_the_token`, `test_panel_origins_are_accepted`, `test_other_origins_are_refused`, `test_watch_without_origin_still_works_for_the_cli`, `test_watch_with_a_session_cookie_needs_a_panel_origin`, `test_a_local_origin_may_use_the_port_of_the_host_header`, `test_the_cookie_docstring_says_what_the_cookie_does`, `test_record_read_band_follows_the_request_environment_not_the_daemons`, `test_record_env_carries_the_strong_threshold`, `test_the_hook_steps_aside_only_for_a_mod_that_is_switched_on`, `test_mod_write_guard_normalizes_the_path`, `test_mod_and_classifier_agree_on_exactly_8_kb`, `test_mod_heartbeat_is_refreshed_when_it_is_an_hour_old`, `test_commit_without_a_data_folder_touches_nothing`, `test_token_is_never_sent_to_a_daemon_that_cannot_prove_it`, `test_token_is_sent_to_a_daemon_that_proves_it`, `test_proof_is_remembered_briefly_and_asked_again_with_a_new_nonce`, `test_without_a_token_nothing_is_proved_and_nothing_is_sent`, `test_a_path_that_is_not_the_daemons_sends_nothing`, `test_a_daemon_that_never_answers_does_not_hold_the_mod`, `test_status_band_and_the_retry_queue_have_a_limit`
- `tests/test_panel_role_aliases.py` (quedan 1, salen 4): `test_status_catalog_names_the_real_id_and_aliases_of_each_role`
- `tests/test_smoke.py` (quedan 17, salen 1): `test_eleven_tools_registered`, `test_the_skill_table_cannot_lie_about_the_tools`, `test_config_defaults`, `test_backend_auth_headers`, `test_config_defaults_without_user_environment`, `test_allowed_models_derived_from_roles`, `test_main_dispatches_known_cli_subcommand`, `test_help_prints_the_help_and_does_not_start_the_server`, `test_version_prints_the_version_and_does_not_start_the_server`, `test_unknown_subcommand_fails_instead_of_hanging`, `test_without_arguments_it_still_starts_the_mcp_server`, `test_the_terminal_warning_only_shows_with_tty_and_on_stderr`, `test_the_warning_does_not_blow_up_with_an_odd_stdin`, `test_the_subcommands_are_defined_only_once`, `test_the_version_module_imports_nothing_from_the_package`, `test_the_three_version_channels_agree`, `test_the_server_does_not_know_the_CLI`

### Ficheros que no cambian

- `tests/test_failure_captures.py` (ningún test depende de la plantilla)
