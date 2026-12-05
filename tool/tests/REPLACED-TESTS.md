# Old-page tests removed or ported in the switch (step 14)

Step 14 made the desk the page at `/` and removed the rack, the stage and New rig's screen. This table lists every old-page test that was removed, beside the desk test that now holds what it held (PLAN.md section 3). Ids are pytest node ids under `tool/tests/`, with parameters where a test had them.

- **replaced**: removed. An existing desk test holds what it held; that test was read to confirm it, not matched by its name.
- **ported**: rewritten against the desk, under the name in the third column. The name is unchanged where the test stayed in its own file.
- **ported (part)**: ported, but one step has no counterpart on the desk. The note names that step.
- **gap**: removed with no desk counterpart, because the desk does not draw what the test pressed. Flagged for the owner.
- **not migrated**: still in the tree and still failing, because the screen it drove is gone. Listed at the end; none of them was deleted.

## Counts

| | ids |
|---|---|
| replaced | 84 |
| ported | 70 |
| ported (part) | 5 |
| gap (removed, no counterpart) | 3 |
| **removed or ported, in the table** | **162** |
| desk tests edited, or removed as contrasts (section 2) | 32 |
| kept tests edited (section 3) | 6 |
| not migrated, still failing (section 4) | 354 |
| &nbsp;&nbsp;of which replaced | 122 |
| &nbsp;&nbsp;of which portable | 153 |
| &nbsp;&nbsp;of which gap | 61 |
| &nbsp;&nbsp;of which dropped by design | 18 |

A parametrised test counts once per parameter.

## 1. Removed or ported

| removed | what it held | replaced by | verdict | note |
|---|---|---|---|---|
| `test_ui_install.py::test_the_manifest_is_served_as_one_and_installs_the_stage` | the manifest, its start, scope, colours and icons | `test_ui_install.py::test_the_manifest_is_served_as_one_and_installs_the_desk` | ported | start_url now `/`; also holds `id` stays `/` |
| `test_ui_install.py::test_offline_the_stage_is_drawn_in_its_three_fonts` | offline at 390x844, display, body and numbers drawn in the bundled fonts | `test_ui_install.py::test_offline_the_phones_desk_is_drawn_in_its_three_fonts` | ported | the stacked desk's unit name, dial name and dial value |
| `test_ui_install.py::test_offline_the_rack_and_a_guide_page_are_drawn_in_their_fonts` | offline at a laptop's size, the page and a guide page in their fonts | `test_ui_install.py::test_offline_the_laptops_desk_and_a_guide_page_are_drawn_in_their_fonts` | ported | the desk's song name and dial name |
| `test_ui_install.py::test_chromium_reads_the_manifest_without_an_error_and_finds_the_page_installable` | Chromium reads the manifest, startUrl, installable | `test_ui_install.py::test_chromium_reads_the_manifest_without_an_error_and_finds_the_page_installable (same name)` | ported | opens `/`; startUrl is `/` |
| `test_ui_install.py::test_no_answer_of_the_agents_is_kept_and_the_pages_files_are_asked_again` | no-store/no-cache headers, no service worker, no CacheStorage | `test_ui_install.py::test_no_answer_of_the_agents_is_kept_and_the_pages_files_are_asked_again (same name)` | ported | opens `/` (the desk) instead of `/#rack` |
| `test_ui_push.py::test_a_change_on_one_page_shows_on_another_in_well_under_a_second` | a bypass and a knob turned on one page show on another, poll stopped, within a second, by the push | `test_ui_push.py::test_a_change_on_one_page_shows_on_another_in_well_under_a_second (same name)` | ported | watched on the phone's desk, changed on the laptop's desk (the delay's light, the overdrive's Tone dial) |
| `test_ui_push.py::test_the_stream_comes_back_after_the_agent_restarts` | the stream reopens after the agent restarts, the rig read at once, the next change pushed | `test_ui_push.py::test_the_stream_comes_back_after_the_agent_restarts (same name)` | ported | the delay's light on the desk (`data-on`) for the stage card's `bypassed` |
| `test_ui_push.py::test_a_page_in_the_background_gives_its_stream_up_and_takes_it_again` | a hidden page closes its stream, shown opens it again | `test_ui_push.py::test_a_page_in_the_background_gives_its_stream_up_and_takes_it_again (same name)` | ported | opens `/` (the desk) |
| `test_ui_push.py::test_a_burst_of_pedal_presses_and_changes_costs_a_bounded_number_of_rig_reads` | bounded rig reads over three pages under a burst of presses and changes | `test_ui_push.py::test_a_burst_of_pedal_presses_and_changes_costs_a_bounded_number_of_rig_reads (same name)` | ported | three phone desks; the Tone dial is on the unit, so no card is opened |
| `test_ui_push.py::test_a_mapped_pedal_swept_reads_the_rig_and_a_footswitch_only_health` | a swept pedal reads the rig, a footswitch only /health | `test_ui_push.py::test_a_mapped_pedal_swept_reads_the_rig_and_a_footswitch_only_health (same name)` | ported | opens `/` (the desk) |
| `test_ui_tuner.py::test_the_rack_has_a_small_tuner_beside_master_in_each_state` | note, octave, signed cents, in-tune and amber tones and colours, no note greyed, needle placed by the cents | `test_ui_desk_left.py::test_the_tuner_follows_the_guitar` | replaced | the pill's place beside the master fader is the rack's layout; the desk's Tuner plate has its place (test_ui_desk_left.py::test_the_column_is_three_plates_in_the_mock_ups_places); the title's words are R.deskTuner's (test_the_tuner_plate_reads_the_tuners_answer_and_always_shows) |
| `test_ui_tuner.py::test_a_rig_without_a_tuner_shows_none_and_is_asked_once_a_second` | no tuner: asked about once a second, the agent reads nothing; one arriving is shown | `test_ui_tuner.py::test_a_rig_without_a_tuner_says_so_and_is_asked_once_a_second` | ported | the desk's plate stays and says "No tuner" where the rack's pill went |
| `test_ui_tuner.py::test_a_rig_going_down_takes_the_tuner_away_without_drawing_the_page_inside_a_draw` | no render inside a render when the rig goes down under the tuner | `test_ui_tuner.py::test_a_rig_going_down_takes_the_note_away_without_drawing_the_page_inside_a_draw` | ported | the plate stays, its note "—" |
| `test_ui_tuner.py::test_the_page_asks_about_ten_times_a_second_on_its_own_route_and_never_through_live` | about 10 Hz on GET /tuner, the poll at its second, the reader stops with no page | `test_ui_tuner.py::test_the_page_asks_about_ten_times_a_second_on_its_own_route_and_never_through_live (same name)` | ported | on the desk |
| `test_ui_tuner.py::test_the_stage_has_a_band_the_width_of_the_stage` | where the tuner is drawn and that it shows with no note | `test_ui_desk_left.py::test_the_column_is_three_plates_in_the_mock_ups_places` | replaced | the stage's band is gone with the stage; the desk's Tuner plate is first in the left column at a fixed box; no note: test_the_tuner_follows_the_guitar |
| `test_ui_tuner.py::test_on_a_phone_the_tuner_strip_is_always_shown[#stage]` | on a phone the tuner is shown, inside the phone's width | `test_ui_desk_phone.py::test_a_phone_gets_the_desk_stacked_with_what_is_played_first` | replaced | the stacked desk's Tuner plate, after Song; nothing wider than the phone: test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names |
| `test_ui_tuner.py::test_on_a_phone_the_tuner_strip_is_always_shown[#rack]` | as [#stage] | `test_ui_desk_phone.py::test_a_phone_gets_the_desk_stacked_with_what_is_played_first` | replaced | as [#stage] |
| `test_ui_tuner.py::test_mute_all_makes_the_tuner_big_and_unmute_puts_it_back` | muted by pedal D (and unmuted), the tuner is there to tune by | `test_ui_tuner.py::test_muted_by_a_pedal_or_the_key_the_tuner_reads_on_in_its_place` | ported | the desk does not make the tuner big: nothing moves (PLAN.md 1); the port holds that muted it reads on at its size. A change of behaviour the owner chose, not the same thing |
| `test_ui_tuner.py::test_the_rack_muted_by_its_own_button_shows_the_big_tuner_under_the_band` | muted by the page's own key, the tuner is there to tune by | `test_ui_tuner.py::test_muted_by_a_pedal_or_the_key_the_tuner_reads_on_in_its_place` | ported | as above, by the desk's Mute key |
| `test_ui_tuner.py::test_on_a_laptop_the_rigs_name_and_state_are_never_cut_by_the_tuner[1024]` | the tuner never squeezes the rig's name and state | `test_ui_desk_left.py::test_the_column_is_three_plates_in_the_mock_ups_places` | replaced | on the desk the tuner has a plate of its own, apart from the Rig plate, at fixed boxes (and test_ui_desk.py::test_nothing_moves_on_the_desk_in_any_state); below 933 px the phone's stacked desk (test_ui_desk_phone.py) |
| `test_ui_tuner.py::test_on_a_laptop_the_rigs_name_and_state_are_never_cut_by_the_tuner[1180]` | as [1024] | `test_ui_desk_left.py::test_the_column_is_three_plates_in_the_mock_ups_places` | replaced | as [1024] |
| `test_ui_tuner.py::test_on_a_laptop_the_rigs_name_and_state_are_never_cut_by_the_tuner[1240]` | as [1024] | `test_ui_desk_left.py::test_the_column_is_three_plates_in_the_mock_ups_places` | replaced | as [1024] |
| `test_ui_tuner.py::test_on_a_laptop_the_rigs_name_and_state_are_never_cut_by_the_tuner[1241]` | as [1024] | `test_ui_desk_left.py::test_the_column_is_three_plates_in_the_mock_ups_places` | replaced | as [1024] |
| `test_ui_tuner.py::test_on_a_laptop_the_rigs_name_and_state_are_never_cut_by_the_tuner[1280]` | as [1024] | `test_ui_desk_left.py::test_the_column_is_three_plates_in_the_mock_ups_places` | replaced | as [1024] |
| `test_ui_tuner.py::test_on_a_laptop_the_rigs_name_and_state_are_never_cut_by_the_tuner[1366]` | as [1024] | `test_ui_desk_left.py::test_the_column_is_three_plates_in_the_mock_ups_places` | replaced | as [1024] |
| `test_ui_tuner.py::test_on_a_laptop_the_rigs_name_and_state_are_never_cut_by_the_tuner[1440]` | as [1024] | `test_ui_desk_left.py::test_the_column_is_three_plates_in_the_mock_ups_places` | replaced | as [1024] |
| `test_ui_tuner.py::test_on_a_laptop_the_rigs_name_and_state_are_never_cut_by_the_tuner[1920]` | as [1024] | `test_ui_desk_left.py::test_the_column_is_three_plates_in_the_mock_ups_places` | replaced | as [1024] |
| `test_ui_blend_cuffs.py::test_a_blended_channels_fader_carries_its_cuffs_and_no_other_does` | a blended channel's fader has its two cuffs at its fades; a channel in no blend has none | `test_ui_desk_rest.py::test_a_blended_strip_carries_its_cuffs_and_a_strip_in_no_blend_keeps_its_lane_empty` | replaced | board's cuffs at 0 and 60, keys' at 30, vocal's lane empty and hidden from a reader |
| `test_ui_blend_cuffs.py::test_a_drag_is_one_change_live_and_one_undo_takes_it_back` | a cuff dragged is one POST /rig/midi/assign, live (no restart), and one Undo puts the fade back | `test_ui_desk_rest.py::test_a_drag_is_one_call_the_old_pages_and_one_undo_takes_it_back` | replaced | the desk's call is checked body for body against the old cuff's (R.cuffCall) |
| `test_ui_blend_cuffs.py::test_the_arrow_keys_move_a_cuff_and_a_key_let_go_is_one_change` | arrows move a cuff a percent, a held key is one change on release, Home/End stop at the other cuff | `test_ui_desk_rest.py::test_the_arrow_keys_move_a_cuff_and_a_key_let_go_is_one_change` | replaced | the upright lane's arrows (Up/Down) |
| `test_ui_blend_cuffs.py::test_a_key_after_an_answer_that_came_while_the_agent_was_busy_moves_from_that_answer` | #275: with /health busy, each key moves from the last answer, and each is sent | `test_ui_desk_ported.py::test_a_key_after_an_answer_that_came_while_the_agent_was_busy_moves_from_that_answer` | ported | ArrowDown on the desk's upright lane; the old test also read the Even row's title, the port reads the fades sent |
| `test_ui_blend_cuffs.py::test_even_puts_both_lanes_back_and_says_the_gap` | Even says the gap, puts both fades back to the whole travel, is off when even | `test_ui_desk_ported.py::test_even_puts_both_lanes_back_and_says_the_gap` | ported | in the desk's channel panel (the old strip's pedal panel, `pedalPanelIn`) |
| `test_ui_blend_cuffs.py::test_locked_the_cuffs_move_nothing` | locked (Play) a cuff is aria-disabled, says why, and a drag or a key sends nothing | `test_ui_desk_rest.py::test_play_holds_the_cuffs_in_place_and_says_edit_first` | replaced | the desk's words ("Held in Play", "Edit first") for the lock's |
| `test_ui_blend_cuffs.py::test_the_pedal_moved_is_a_line_on_the_travel` | the pedal's place, a line on the lane, hidden until heard, at 100% and 0% | `test_ui_desk_ported.py::test_the_pedal_moved_is_a_line_on_the_travel` | ported | `bottom` on the desk's upright lane for the old `left` |
| `test_ui_blend_cuffs.py::test_at_phone_width_the_cuffs_are_a_thumb_high_and_nothing_spills` | on a phone each cuff is a thumb and nothing spills past the window | `test_ui_desk_phone.py::test_the_amp_its_panel_the_cuffs_and_the_pedals_popover_are_thumbs_too` | replaced | the stacked desk's cuffs; nothing sideways: test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names |
| `test_ui_blend_cuffs.py::test_stacked_cuffs_at_the_right_end_can_be_pulled_apart` | cuffs stacked at 99/100 are pulled apart by the first move: the start one way, the end the other | `test_ui_desk_rest.py::test_an_upright_lane_reads_from_its_foot_and_picks_as_the_old_one_does` | replaced | `R.deskCuffPick([99, 100], ...)` holds the end case; in the browser, stacked cuffs: test_ui_desk_rest.py::test_a_press_on_stacked_cuffs_drags_the_one_the_move_goes_towards |
| `test_ui_rigbin.py::test_the_running_rigs_delete_is_off_with_the_reason_on_hover` | the running rig's Delete is off, the reason in its title | `test_ui_desk_library.py::test_a_rigs_row_starts_or_switches_and_only_switch_asks` | replaced | `R.deskRigRows`: the rig up's Delete off, "Up now", "running rig" in its title; in the browser too: test_ui_rigbin.py::test_the_running_rigs_row_follows_a_switch_made_elsewhere (ported) |
| `test_ui_rigbin.py::test_the_running_rigs_row_follows_a_switch_made_elsewhere` | a switch made elsewhere moves which row is the running rig's | `test_ui_rigbin.py::test_the_running_rigs_row_follows_a_switch_made_elsewhere (same name)` | ported | on the desk's Rigs tab, by its Delete's title |
| `test_ui_rigbin.py::test_delete_moves_the_file_out_at_once_and_undo_moves_it_back` | Delete acts at once, no confirm, the file goes; Undo puts it back | `test_ui_desk_library.py::test_rigs_switch_on_a_second_press_and_delete_save_as_and_revert_act_at_once` | replaced | the desk's: the POST, the file gone, the row gone, Undo named for it, the file back |
| `test_ui_rigbin.py::test_two_deletes_are_undone_newest_first` | two deletes undone newest first | `test_ui_rigbin.py::test_two_deletes_are_undone_newest_first (same name)` | ported | on the desk's Rigs tab and Undo key |
| `test_ui_rigbin.py::test_the_old_record_of_undos_is_let_go_as_the_page_loads` | the retired `sushi-rig.binned` key is removed as the page loads and never offered | `test_ui_rigbin.py::test_the_old_record_of_undos_is_let_go_as_the_page_loads (same name)` | ported | on the desk |
| `test_ui_rigbin.py::test_a_refused_delete_is_said_in_a_few_words_and_stays_until_dismissed` | a refused delete said in a few words, the agent's reason in a title, the file kept | `test_ui_rigbin.py::test_a_refused_delete_is_said_in_a_few_words_and_the_file_stays` | ported | the desk's line says it; "stays until dismissed" was the rack's zone; the desk keeps earlier messages in the Messages tab (test_ui_desk_tabs.py) |
| `test_ui_rigbin.py::test_the_stage_picker_has_no_delete` | the stage, locked or not, could not delete a rig | `test_ui_desk_library.py::test_play_holds_what_changes_files_or_the_rig_each_press_refused_and_nothing_sent` | replaced | the stage is gone; on the desk Delete is in the Rigs tab, held in Play, each press refused and nothing sent |
| `test_ui_dismiss.py::test_a_box_dismissed_on_the_rack_stays_hidden_over_a_reload_until_it_happens_again` | a problem dismissed is hidden, kept in this browser over a reload, and shown again when it happens again | `test_ui_desk_tabs.py::test_a_problem_dismissed_in_messages_is_hidden_on_the_old_rack_too_until_it_happens_again` | replaced | the desk's Messages tab: dismissed, stored, the page loaded again and still hidden, then happening again shows it (the test's old-rack lines are taken out: see the edits below) |
| `test_ui_dismiss.py::test_show_hidden_brings_the_band_and_its_fix_back` | Show hidden brings what was dismissed back | `test_ui_desk_tabs.py::test_a_problem_dismissed_in_messages_is_hidden_on_the_old_rack_too_until_it_happens_again` | replaced | the desk's "Show hidden" key (m:show) brings the row back and empties what is kept; the band and its fix were the rack's: the desk says a fault by its lamp, which a dismissal never hides (same test) |
| `test_ui_dismiss.py::test_the_band_dismissed_on_a_phones_stage_locked_and_its_box_with_it` | dismissing works locked, and one dismissal hides a fault wherever it is said | `test_ui_desk_tabs.py::test_a_problem_dismissed_in_messages_is_hidden_on_the_old_rack_too_until_it_happens_again` | replaced | dismissed in Play; one key per fault (test_ui_dismiss.py::test_the_band_and_the_status_box_of_one_fault_share_its_key, kept); a phone's Messages tab: test_ui_desk_phone.py::test_the_panel_opens_over_the_whole_column_its_tabs_in_rows_and_every_target_a_thumb |
| `test_ui_dismiss.py::test_a_box_on_the_stage_is_dismissed_with_its_own_x` | each problem has its own dismiss | `test_ui_desk_tabs.py::test_a_problem_dismissed_in_messages_is_hidden_on_the_old_rack_too_until_it_happens_again` | replaced | each Messages row has its Dismiss, its title and label checked |
| `test_ui_dismiss.py::test_a_standing_problem_stays_hidden_until_it_changes_and_is_forgotten_once_it_clears` | a dismissal is kept until the problem changes and forgotten once it clears | `test_ui_dismiss.py::test_a_dismissal_is_forgotten_once_its_problem_has_cleared_and_its_source_was_read` | replaced | the decision (kept, rig.js); the desk drawing rows by the same keys: test_ui_desk_tabs.py::test_a_problem_dismissed_is_hidden_and_show_hidden_is_off_while_none_is and test_ui_desk_tabs.py::test_a_problem_dismissed_in_messages_is_hidden_on_the_old_rack_too_until_it_happens_again |
| `test_ui_dismiss.py::test_storage_that_refuses_still_hides_the_box_for_the_pages_life` | storage that throws still hides a dismissed problem for the page's life | `test_ui_dismiss.py::test_storage_that_refuses_still_hides_the_box_for_the_pages_life (same name)` | ported | in the desk's Messages tab |
| `test_ui_dismiss.py::test_another_tabs_dismissal_is_seen` | another tab's dismissal is seen at once (the storage event) | `test_ui_dismiss.py::test_another_tabs_dismissal_is_seen (same name)` | ported | in the desk's Messages tab |
| `test_ui_dismiss.py::test_sushi_unreachable_dismissed_stays_hidden_over_polls_and_a_reload_until_it_answers` | Sushi unreachable, its words changing each read, stays dismissed until it answers | `test_ui_dismiss.py::test_sushi_unreachable_is_keyed_steadily_and_read_from_live` | replaced | its key steady whatever its words (kept, rig.js); the desk's rows keyed by it and kept over a reload: test_ui_desk_tabs.py::test_a_problem_dismissed_in_messages_is_hidden_on_the_old_rack_too_until_it_happens_again |
| `test_ui_dismiss.py::test_the_last_error_of_a_failed_read_stays_hidden_while_its_words_and_time_change` | a failed read's dismissal holds while its words and time change | `test_ui_dismiss.py::test_a_failed_read_of_sushi_is_keyed_by_its_command_kind_and_run_not_its_words_or_time` | replaced | the key (kept, rig.js) with test_ui_dismiss.py::test_a_failed_reads_dismissal_is_carried_to_its_record_once_live_answers (kept); the desk's rows: test_ui_desk_tabs.py::test_a_problem_dismissed_in_messages_is_hidden_on_the_old_rack_too_until_it_happens_again |
| `test_ui_help.py::test_the_racks_help_opens_the_guide_and_its_way_back_returns_to_the_rack` | Help opens the guide, and its Back returns to the screen it came from | `test_ui_desk_tabs.py::test_help_opens_the_guide_and_its_back_comes_back_to_the_desk` | replaced | from the desk's Help tab, Back to `/#desk`, the desk drawn again |
| `test_ui_help.py::test_the_racks_features_link_to_their_guides` | each feature's link names its guide page and heading | `test_ui_desk_tabs.py::test_the_guides_pages_from_the_desk_come_back_to_it` | replaced | the desk's eleven links (`R.deskHelpLinks`): each a known page, `from=desk`; each served (200) and a thumb: test_ui_desk_tabs.py::test_help_opens_the_guide_and_its_back_comes_back_to_the_desk |
| `test_ui_help.py::test_the_stages_help_at_a_phones_width_is_small_opens_its_guide_and_comes_back_to_the_stage` | at a phone's width, Help opens its guide and comes back | `test_ui_desk_tabs.py::test_help_opens_the_guide_and_its_back_comes_back_to_the_desk` | replaced | the stage is gone; each desk link a thumb (44 px) and Back to the desk; on a phone, the Help tab: test_ui_desk_phone.py::test_the_panel_opens_over_the_whole_column_its_tabs_in_rows_and_every_target_a_thumb |
| `test_ui_help.py::test_the_record_heads_help_link_makes_it_no_taller_and_record_moves_nothing_up[320]` | the stage's record head kept its height with its Help link, so Record did not move | `test_ui_desk_left.py::test_nothing_moves_in_the_left_column_in_any_state` | replaced | the desk has no Help link on its Record plate (Recording is in the Help tab, test_ui_desk_tabs.py::test_the_guides_pages_from_the_desk_come_back_to_it); the plate's parts hold through every state |
| `test_ui_help.py::test_the_record_heads_help_link_makes_it_no_taller_and_record_moves_nothing_up[390]` | as [320], at a phone's width | `test_ui_desk_phone.py::test_nothing_moves_on_the_stacked_desk_in_any_state` | replaced | the stacked desk's walk |
| `test_ui_help.py::test_no_lock_note_stands_above_the_cards_locked_or_not[320]` | the stage drew no lock note above its cards, locked or not, so nothing moved | `test_ui_desk_phone.py::test_nothing_moves_on_the_stacked_desk_in_any_state` | replaced | the stacked desk in Play and Edit, nothing moving |
| `test_ui_help.py::test_no_lock_note_stands_above_the_cards_locked_or_not[390]` | as [320] | `test_ui_desk_phone.py::test_nothing_moves_on_the_stacked_desk_in_any_state` | replaced | as [320] |
| `test_ui_help.py::test_the_new_rig_screen_and_a_load_panel_link_to_their_guides` | New rig and Load channel link to their guide headings | `test_ui_desk_tabs.py::test_the_guides_pages_from_the_desk_come_back_to_it` | replaced | "New rig" and "Load channel" among the desk's links, each a known heading (test_ui_help.py::test_each_help_link_names_a_page_and_heading_the_served_guide_has, kept, holds the headings exist) |
| `test_ui_help.py::test_the_amp_card_links_to_setting_the_amp` | the amp links to setting the amp | `test_ui_desk_tabs.py::test_the_guides_pages_from_the_desk_come_back_to_it` | replaced | "The amp" among the desk's links |
| `test_ui_mix.py::test_a_page_that_loads_shows_the_nearest_mix_and_moves_nothing` | a saved hall off Mix's curve shows the nearest point, says so, hides the three levels, sends nothing | `test_ui_mix.py::test_a_page_that_loads_shows_the_nearest_mix_and_moves_nothing` | ported | on the hall's unit: Mix dial at the nearest point, the note in the dial pair's title, Room size and Reverb time on the unit, no level dial on unit or panel, nothing sent over polls |
| `test_ui_mix.py::test_one_step_of_mix_is_one_change_and_one_undo` | one key step of Mix is one batched POST, one log entry, one undo | `test_ui_mix.py::test_one_step_of_mix_is_one_change_and_one_undo` | ported | same assertions, the unit's dial in place of the rack's knob |
| `test_ui_mix.py::test_ten_steps_of_mix_cost_no_more_undos_than_ten_steps_of_a_knob` | ten steps of Mix and of Drive each coalesce; no undo leaves the levels part-way | `test_ui_mix.py::test_ten_steps_of_mix_cost_no_more_undos_than_ten_steps_of_a_knob` | ported | same assertions, the hall's and overdrive's unit dials |
| `test_ui_mix.py::test_a_level_sushi_refuses_part_way_puts_back_the_ones_already_set` | a refused level puts back the ones set; the refusal is said with Sushi's words | `test_ui_mix.py::test_a_level_sushi_refuses_part_way_puts_back_the_ones_already_set` | ported | same calls and levels; the refusal on the desk's message line (text), Sushi's words and 'put back dry' in its title |
| `test_ui_mix.py::test_a_mix_typed_in_is_saved_as_its_three_levels` | a Mix typed in is sent and saved as three levels, the rest as it was | `test_ui_mix.py::test_a_mix_typed_in_is_saved_as_its_three_levels` | ported | typed in the hall panel's Mix field, saved with the desk's Save key, the same file checks |
| `test_ui_midi_assign.py::test_a_switch_is_assigned_to_an_effects_on_off_from_its_row_and_plays_now` | A on an effect's on/off from its badge: options, the Pedals summary before and after, the result line, the file, a press plays | `test_ui_desk_ported.py::test_a_switch_is_assigned_to_an_effects_on_off_from_its_key_and_plays_now` | ported | from the unit's pedal key: same options, Pedals list before and after, key label, the line and its title, the file, a press plays |
| `test_ui_midi_assign.py::test_a_control_in_use_says_where_it_is_and_moves_at_once_saying_where_it_came_off` | A moved from overdrive to vocal with no confirm; the option and the result say where | `test_ui_desk_ported.py::test_a_control_in_use_says_where_it_is_and_moves_at_once_saying_where_it_came_off` | ported | the unit key, then the channel panel's Pedal section; same option text, no confirm, 'came off' in the line's title, the file, the Pedals list |
| `test_ui_midi_assign.py::test_none_takes_a_control_off_and_the_map_goes_with_the_last` | none takes A off and the file's map goes | `test_ui_desk_ported.py::test_none_takes_a_control_off_and_the_map_goes_with_the_last` | ported | same, from the unit key; the Pedals list says nothing on this rig |
| `test_ui_midi_assign.py::test_locked_the_panel_shows_the_assignment_and_assigns_nothing` | locked: the panel's selects off, the lock's words, nothing assigned; unlocked it works | `test_ui_desk_keys.py::test_in_play_the_ears_remove_and_the_pedal_are_held_and_in_edit_they_work` | replaced | in Play the pedal key is held: no popover, 'Edit first', the why in its title, nothing sent; in Edit it opens and assigns. The assignment stays in the key's label (test_ui_desk_keys.py::test_the_pedal_key_opens_the_old_rows_panel_and_assigns_as_it_does) |
| `test_ui_midi_assign.py::test_a_pedal_on_a_parameter_from_the_effects_row_offers_the_restart` | a sweep: the profile's options, written, 'plays when restarts', the summary, then the Restart offer pressed | `test_ui_desk_ported.py::test_a_pedal_on_a_parameter_from_the_effects_key_says_it_plays_on_a_restart` | ported (part) | all but the last: the desk draws no offer on its line, so there is no Restart to press (GAP, flagged) |
| `test_ui_midi_assign.py::test_a_pedal_on_a_channels_volume_from_its_strip` | the pedal on vocal's volume: options, the summary, the file, and the strip's volume says 'driven by pedal' | `test_ui_desk_ported.py::test_a_pedal_on_a_channels_volume_from_its_panel` | ported (part) | from the channel panel: options, file, Pedals list. The desk's fader has no 'driven by pedal' for a volume pedal (its 'Pedal sets it' is a blend's: test_ui_desk_mix.py), so that line is not held (GAP, flagged) |
| `test_ui_midi_assign.py::test_the_compilers_refusal_is_said_in_the_panel_and_nothing_is_written` | an unsaved echo cannot take A: the compiler's words, nothing written | `test_ui_desk_ported.py::test_the_compilers_refusal_is_said_on_the_line_and_nothing_is_written` | ported | the line 'Not assigned', the compiler's words in its title (over lines), the file unchanged, the Pedals list. The old zone's role=alert is not the desk's (its line is role=status) |
| `test_ui_midi_assign.py::test_the_heard_light_and_the_pedals_value` | B lights when pressed and goes out; the pedal row's value 90 | `test_ui_desk_ported.py::test_the_heard_light_the_pedals_value_and_the_light_in_words` | ported | the Pedals list: lit then out, heard-once kept, value 90, nothing assigned |
| `test_ui_midi_assign.py::test_a_light_is_said_in_words_too` | not heard yet / heard just now / heard before | `test_ui_desk_ported.py::test_the_heard_light_the_pedals_value_and_the_light_in_words` | ported | the same words in the desk row's .desk-pedal-said |
| `test_ui_midi_assign.py::test_the_device_state_is_said_plainly` | fbv listening / not connected / waiting (title) / listening | `test_ui_desk_ported.py::test_the_device_state_is_said_plainly` | ported | the Pedals list's line, the same words and title |
| `test_ui_midi_assign.py::test_a_rig_with_no_device_shows_nothing_new` | no device: no Pedals section, no badges | `test_ui_desk_ported.py::test_a_rig_with_no_device_offers_no_pedal` | ported | the desk keeps each unit's pedal key in place (#280), off, 'No pedal board on this rig.', a press opens nothing; 'No pedals' in the list is test_ui_desk_tabs.py::test_the_pedals_list_says_none_where_the_machine_has_no_pedals |
| `test_ui_midi_assign.py::test_at_phone_width_the_badges_and_panels_fit[page fonts]` | at 390 px: badges are thumbs, nothing past the window, no sideways scroll | `test_ui_desk_ported.py::test_at_phone_width_the_pedal_keys_and_panels_fit[page fonts]` | ported | the stacked desk at 390x844: the pedal popover and a channel panel's Pedal section pass assert_fits (thumbs, nothing past, no scroll, no cut text) |
| `test_ui_midi_assign.py::test_at_phone_width_the_badges_and_panels_fit[a wider fallback font]` | as above with a wider font | `test_ui_desk_ported.py::test_at_phone_width_the_pedal_keys_and_panels_fit[a wider fallback font]` | ported | as above with the same wider font |
| `test_ui_midi_assign.py::test_the_badge_names_its_panel_and_has_the_focus_back_after_an_assignment` | aria-controls names the panel; the focus back on the badge after a choice | `test_ui_desk_keys.py::test_the_pedal_key_opens_the_old_rows_panel_and_assigns_as_it_does` | replaced | the key's aria-controls holds the .pedal-panel; after a choice the popover closes and the key has the focus |
| `test_ui_midi_assign.py::test_the_panel_says_the_locks_own_words` | the panel's lock note carries R.lockRefusal's words | `test_ui_desk_keys.py::test_in_play_the_ears_remove_and_the_pedal_are_held_and_in_edit_they_work` | replaced | in Play the key's title carries the Play rule's words for 'assigning a pedal' (R.playHeld), and the line says Edit first |
| `test_ui_midi_assign.py::test_a_save_as_whose_file_waits_for_a_restart_says_so_and_offers_it` | Save as after a volume pedal: 'plays as it was loaded until it restarts', then the Restart offer pressed | `test_ui_desk_ported.py::test_a_save_as_whose_file_waits_for_a_restart_says_so` | ported (part) | Save as from the library's Rigs tab; the line and its title say so. No Restart offer on the desk (GAP, flagged) |
| `test_ui_midi_assign.py::test_the_pedals_line_says_not_linked_while_sushis_input_is_not_there` | the Pedals line: listening / listening, not linked (title) / listening | `test_ui_desk_ported.py::test_the_pedals_line_says_not_linked_while_sushis_input_is_not_there` | ported | the Pedals list's line, the same words and title |
| `test_ui_midi_assign.py::test_a_sweep_refused_for_unsaved_work_is_saved_then_assigned_and_the_restart_offered` | refused for unsaved work: Save & assign saves then assigns, the Restart offered with focus | `test_ui_desk_ported.py::test_a_sweep_refused_for_unsaved_work_says_save_first_and_writes_nothing` | ported (part) | the refusal on the line, 'save first' in its title, nothing written; then Save (the desk's key) and assigning again writes it. Save & assign and the Restart offer are not on the desk (GAP, flagged) |
| `test_ui_midi_assign.py::test_save_then_assign_waits_for_its_own_save_and_is_off_while_one_runs` | Save & assign is off while a save runs and follows only its own save | `` | gap | NO DESK COUNTERPART: the desk draws no offers on its line, so Save & assign cannot be pressed (saveThenAssign in app.js is unreachable from the desk). Flagged for the owner |
| `test_ui_midi_assign.py::test_save_then_assign_assigns_nothing_when_its_save_is_refused` | Save & assign assigns nothing after a refused save | `` | gap | NO DESK COUNTERPART, as above |
| `test_ui_midi_assign.py::test_a_file_whose_map_waits_for_a_restart_offers_it_in_pedals` | a file whose pedal map is not playing yet: Pedals says so and offers the restart | `` | gap | NO DESK COUNTERPART: the desk's Pedals list does not say 'Not playing yet' (R.pedalBehind is not drawn on the desk) and there is no Restart offer. R.pedalBehind's words stay held by test_ui_midi_assign.py::test_the_link_and_the_maps_restart_as_rig_js_says_them. Flagged |
| `test_ui_layout_hold.py::test_unlocking_grows_the_lock_and_moves_mute_all_and_the_master_left` | asserted the old rack MOVES in this state (it described the page that failed the rule): unlocked: the rack's lock grows, Mute all and the master move left | `test_ui_desk.py::test_nothing_moves_on_the_desk_in_any_state[harder]` | replaced | the desk's Edit states (modes(): Edit's first press, and Edit): nothing moves (on the harder rig, as the rack's walk was; the plain rig's run holds the same) |
| `test_ui_layout_hold.py::test_muting_drops_the_header_and_drops_everything_under_it_further` | asserted the old rack MOVES in this state (it described the page that failed the rule): muted: the rack's header drops and all under it | `test_ui_desk.py::test_nothing_moves_on_the_desk_in_any_state[harder]` | replaced | the desk's muted() states: nothing moves (on the harder rig, as the rack's walk was; the plain rig's run holds the same) |
| `test_ui_layout_hold.py::test_a_problem_in_the_header_drops_everything` | asserted the old rack MOVES in this state (it described the page that failed the rule): a problem in the header drops everything | `test_ui_desk.py::test_nothing_moves_on_the_desk_in_any_state[harder]` | replaced | the desk's problems(s, 1) and problems(s, 2): nothing moves (on the harder rig, as the rack's walk was; the plain rig's run holds the same) |
| `test_ui_layout_hold.py::test_a_question_in_the_activity_zone_drops_everything_under_it` | asserted the old rack MOVES in this state (it described the page that failed the rule): a question in the activity zone drops everything under it | `test_ui_desk.py::test_nothing_moves_on_the_desk_in_any_state[harder]` | replaced | the desk's question(): nothing moves (on the harder rig, as the rack's walk was; the plain rig's run holds the same) |
| `test_ui_layout_hold.py::test_switching_a_plugin_off_shrinks_its_row_and_moves_its_light_and_those_below` | asserted the old rack MOVES in this state (it described the page that failed the rule): a plugin off shrinks its row and moves those below | `test_ui_desk.py::test_nothing_moves_on_the_desk_in_any_state[harder]` | replaced | the desk's plugin_off(s): nothing moves (on the harder rig, as the rack's walk was; the plain rig's run holds the same) |
| `test_ui_layout_hold.py::test_a_rig_switching_takes_the_plugins_away` | asserted the old rack MOVES in this state (it described the page that failed the rule): a rig switching takes the plugins away | `test_ui_desk.py::test_nothing_moves_on_the_desk_in_any_state[harder]` | replaced | the desk's switching(s): nothing moves (on the harder rig, as the rack's walk was; the plain rig's run holds the same) |
| `test_ui_layout_hold.py::test_the_engine_down_drops_the_header_and_takes_the_plugins_and_volume_away` | asserted the old rack MOVES in this state (it described the page that failed the rule): the engine down drops the header and takes plugins and volume away | `test_ui_desk.py::test_nothing_moves_on_the_desk_in_any_state[harder]` | replaced | the desk's 'the engine down': nothing moves (on the harder rig, as the rack's walk was; the plain rig's run holds the same) |
| `test_ui_layout_hold.py::test_the_whole_walk_on_todays_rack_reports_every_state` | asserted the old rack MOVES in this state (it described the page that failed the rule): the whole walk on the rack reports every state | `test_ui_desk.py::test_nothing_moves_on_the_desk_in_any_state[harder]` | replaced | the desk's whole walk: every state seen, nothing moves, each state left cleanly (on the harder rig, as the rack's walk was; the plain rig's run holds the same) |
| `test_ui_visualiser.py::test_a_click_that_puts_the_page_back_reaches_nothing_under_it` | a click under the visualiser puts the page back and reaches nothing (the Stage link not followed, no click/pointerdown); the next click is the page's | `test_ui_visualiser.py::test_a_click_that_puts_the_page_back_reaches_nothing_under_it` | ported | the same counts, the click on the desk's Load plate: Help not opened, then opened by the next click |
| `test_ui_visualiser.py::test_a_tap_that_puts_the_page_back_reaches_nothing_under_it` | as the click, by touch | `test_ui_visualiser.py::test_a_tap_that_puts_the_page_back_reaches_nothing_under_it` | ported | as the click, by touch, on the Load plate |
| `test_ui_visualiser.py::test_a_key_that_puts_the_page_back_reaches_nothing_under_it[Enter]` | Enter on the focused Stage link does not follow it | `test_ui_visualiser.py::test_a_key_that_puts_the_page_back_reaches_nothing_under_it[Enter]` | ported | Enter on the desk's Help key does not open Help |
| `test_ui_visualiser.py::test_a_key_that_puts_the_page_back_reaches_nothing_under_it[ ]` | Space on the foot line's checkbox does not untick it | `test_ui_visualiser.py::test_a_key_that_puts_the_page_back_reaches_nothing_under_it[ ]` | ported | Space on Help's Visualiser switch does not switch it off (it passed on the desk only because the hidden checkbox was never touched) |
| `test_ui_visualiser.py::test_a_key_whose_release_goes_elsewhere_does_not_leave_it_catching[blur]` | a lost key release (blur) does not leave it catching: the next click follows the link | `test_ui_visualiser.py::test_a_key_whose_release_goes_elsewhere_does_not_leave_it_catching[blur]` | ported | the next click opens Help |
| `test_ui_visualiser.py::test_a_key_whose_release_goes_elsewhere_does_not_leave_it_catching[hidden]` | as [blur], the page hidden | `test_ui_visualiser.py::test_a_key_whose_release_goes_elsewhere_does_not_leave_it_catching[hidden]` | ported | as [blur] |
| `test_ui_visualiser.py::test_it_lets_go_of_the_page_within_its_ceiling_whatever_is_held` | a held key never released: off by the ceiling, the next click is the page's | `test_ui_visualiser.py::test_it_lets_go_of_the_page_within_its_ceiling_whatever_is_held` | ported | the next click opens Help |
| `test_ui_visualiser.py::test_a_visualiser_that_cannot_be_made_closes_its_audio_and_is_not_tried_again` | no WebGL: audio closed, said Off with 'Reload the page' in the title, not tried again until the box is ticked again | `test_ui_visualiser.py::test_a_visualiser_that_cannot_be_made_closes_its_audio_and_is_not_tried_again` | ported | the same; said in Help's note; off and on with Help's switch |
| `test_ui_visualiser.py::test_the_off_switch_is_kept_in_this_browser` | unticked is kept over a reload, refused 'Off.', and ticked it shows | `test_ui_visualiser.py::test_the_off_switch_is_kept_in_this_browser` | ported | Help's switch, the same checks |
| `test_ui_visualiser.py::test_the_idle_time_is_set_from_the_page` | the idle field: kept, timed on the fake clock, held to its bounds | `test_ui_visualiser.py::test_the_idle_time_is_set_from_the_page` | ported | Help's Idle time field, the same timings and bounds |
| `test_ui_visualiser.py::test_xruns_rising_while_it_listens_stop_it_until_it_is_switched_on_again` | xruns stop it, said, until ticked again | `test_ui_visualiser.py::test_xruns_rising_while_it_listens_stop_it_until_it_is_switched_on_again` | ported | the same; said in Help's note; Help's switch |
| `test_ui_visualiser.py::test_what_it_heard_is_said_on_the_line` | the browser's choice said; an input and channel chosen are kept and heard | `test_ui_visualiser.py::test_what_it_heard_is_said_in_help` | ported | Help's note, Input and Channel pickers, the same checks |
| `test_ui_visualiser.py::test_the_rigs_output_chosen_by_hand_keeps_its_lease` | the rig's output chosen by hand keeps its lease | `test_ui_visualiser.py::test_the_rigs_output_chosen_by_hand_keeps_its_lease` | ported | chosen in Help's Input picker, the same checks |
| `test_ui_visualiser.py::test_the_look_is_chosen_on_the_line_and_kept_in_this_browser` | the line's controls in order; Look's options; kept over a reload; shown; a new pick taken up | `test_ui_visualiser.py::test_the_look_is_chosen_in_help_and_kept_in_this_browser` | ported | Help's Look picker: options, kept, reload, shown, taken up. The order of the settings is test_ui_desk_rest.py::test_the_load_plate_opens_help_where_the_visualisers_settings_are_each_a_word_or_two |
| `test_ui_visualiser.py::test_equaliser_looks_that_cannot_be_made_give_back_butterchurns_context` | no 2D canvas: off, butterchurn's context given back, retried afresh when ticked again | `test_ui_visualiser.py::test_equaliser_looks_that_cannot_be_made_give_back_butterchurns_context` | ported | the same; Help's switch |
| `test_ui.py::test_a_new_rig_is_made_from_the_pickers_screen_and_offered_to_switch_to` | roles in the input picker, two channels on one input, the file written, the commit note, the form made fresh, the switch | `test_ui_desk_ported.py::test_a_new_rig_is_made_from_the_desks_form_and_offered_to_switch_to` | ported (part) | the desk's result offers no Switch: the port switches from the Rigs row's two presses, and asserts the result has no Switch |
| `test_ui.py::test_stereo_is_offered_only_where_the_role_allows_it` | stereo off for a one-port role with why; on for mono_to_stereo; a pair stereo only | `test_ui_desk_ported.py::test_stereo_is_offered_only_where_the_role_allows_it_on_the_desks_form` | ported | the desk's form is the quiet one: the reason is the width picker's title, not a line under it |
| `test_ui.py::test_add_channel_refuses_past_the_ceiling_with_the_compilers_reason` | a fourth channel refused with the output count; removing one clears it | `test_ui_desk_ported.py::test_add_channel_on_the_desks_form_refuses_past_the_ceiling_with_the_compilers_reason` | ported | same form, same words |
| `test_ui.py::test_the_agents_refusals_of_a_new_rig_are_shown_in_place` | a taken name, a copied chain past the naming rule, a role gone from the machine file with its lines | `test_ui_desk_ported.py::test_the_agents_refusals_of_a_new_rig_are_shown_in_place_on_the_desk` | ported | same steps and asserts |
| `test_ui.py::test_a_new_rig_that_moves_program_numbers_says_so_with_the_table` | the program-number note and its table in the result's title | `test_ui_desk_ported.py::test_a_new_rig_that_moves_program_numbers_says_so_with_the_table_on_the_desk` | ported | same |
| `test_ui.py::test_an_edit_of_the_running_rig_with_unsaved_work_is_refused_in_place` | an input change refused for unsaved work, Save first; after Save it goes through | `test_ui_desk_ported.py::test_an_input_change_with_unsaved_work_is_refused_on_the_line_until_saved` | ported | the desk's channel panel and line; the unsaved change made through the agent, as the desk's Save test makes it |
| `test_ui.py::test_an_edits_answer_is_shown_even_when_a_poll_lands_while_it_is_written` | a slow write while the run changes: its answer is still said | `test_ui_desk_ported.py::test_an_input_changes_answer_is_said_even_when_a_poll_lands_while_it_is_written` | ported | the run change closes the channel's panel on the desk (by design), so the file is read for the new input instead of the panel's line |
| `test_ui.py::test_an_amp_change_carla_does_not_answer_shows_the_agents_reason` | Carla silent: the reason said, the control marked failed, nothing sent | `test_ui_desk_ported.py::test_an_amp_change_carla_does_not_answer_is_said_on_the_line_and_its_dial` | ported | the line's title and the amp unit's failed dial |
| `test_ui.py::test_a_model_change_that_failed_says_so_and_whether_the_old_one_is_back` | a failed model change said with Carla's words and the old model back | `test_ui_desk_ported.py::test_a_model_load_that_failed_says_so_and_that_the_old_one_is_back` | ported | Load's two presses in place of the lock and Restart amp? |
| `test_ui.py::test_a_model_copied_in_while_the_page_is_open_shows_in_the_picker` | /amp/models asked again on its own interval, not every poll, and a new model listed | `test_ui_desk_ported.py::test_a_model_copied_in_while_the_desk_is_open_shows_in_the_amps_picker` | ported | the amp panel's picker |
| `test_ui.py::test_a_rig_with_the_same_names_and_another_plugin_gets_that_plugins_profile[config_name]` | a new run with the same names re-reads which plugin each is | `test_ui_desk_ported.py::test_a_rig_with_the_same_names_and_another_plugin_gets_that_plugins_profile_on_the_desk[config_name]` | ported | the unit's dials become the profile's three, Drive 0.50 |
| `test_ui.py::test_a_rig_with_the_same_names_and_another_plugin_gets_that_plugins_profile[started_at]` | as above | `test_ui_desk_ported.py::test_a_rig_with_the_same_names_and_another_plugin_gets_that_plugins_profile_on_the_desk[started_at]` | ported | as above |
| `test_ui.py::test_a_rig_with_the_same_names_and_another_plugin_gets_that_plugins_profile[rig switch in the log]` | as above | `test_ui_desk_ported.py::test_a_rig_with_the_same_names_and_another_plugin_gets_that_plugins_profile_on_the_desk[rig switch in the log]` | ported | as above |
| `test_ui.py::test_profile_problems_are_shown_once_and_not_fetched_for_again` | a loader problem said, /profiles asked once, the good profile used | `test_ui_desk_ported.py::test_profile_problems_are_said_once_on_the_desk_and_not_fetched_for_again` | ported | said in Messages (the line opens it) where the old header's box said it |
| `test_ui.py::test_profiles_and_names_that_fail_to_arrive_are_asked_for_again_and_hold_nothing_up` | failed /profiles and a held /library: the chain still shows, both asked again, the problem gone | `test_ui_desk_ported.py::test_profiles_and_names_that_fail_to_arrive_are_asked_for_again_and_hold_the_desk_up_for_nothing` | ported | Messages in place of the header's box |
| `test_ui.py::test_a_toggle_control_on_a_linear_scale_says_whether_it_is_on` | aria-pressed follows the value either side of half; a press sends 0 | `test_ui_desk_ported.py::test_a_toggle_control_on_a_linear_scale_says_whether_it_is_on_in_the_desks_panel` | ported | the desk's panel draws the profile's controls |
| `test_ui.py::test_the_rack_shows_the_open_chain_as_a_row_of_cards_with_the_profiles_controls` | the open chain, a card per plugin, the profile's controls | `test_ui_desk_rack.py::test_the_rack_shows_the_open_chain_as_units_and_a_tab_per_channel_and_master` | replaced | units per plugin, tabs per channel; the profile's dials in test_a_unit_has_up_to_three_dials_the_profiles_choice_first |
| `test_ui.py::test_a_turned_knob_is_heard_at_once_and_marked_unsaved` | a turn sent at once and counted unsaved | `test_ui_desk_rig.py::test_save_is_lit_with_something_to_save_and_writes_the_file` | replaced | the send: test_ui_desk_rack.py::test_a_dial_and_a_light_send_what_the_old_rack_sends |
| `test_ui.py::test_a_knob_turns_by_dragging_with_a_pointer` | a pointer drag turns a control | `test_ui_desk.py::test_a_dial_dragged_neither_flickers_undo_nor_reads_it_until_it_rests` | replaced | the desk's dial dragged with a pointer |
| `test_ui.py::test_a_refused_change_shows_the_agents_reason_and_the_rigs_value` | a refused turn says why and shows the rig's value | `test_ui_desk_rack.py::test_a_refused_dial_and_light_say_so_and_the_next_good_send_clears_it` | replaced |  |
| `test_ui.py::test_bypass_and_undo_are_one_tap_each` | the light one press, undo one press | `test_ui_desk_rack.py::test_dials_and_lights_work_in_play_and_in_edit` | replaced | undo: test_ui_desk.py::test_undo_takes_back_the_last_change_and_says_so_on_the_line |
| `test_ui.py::test_reordering_is_refused_while_locked_and_works_once_unlocked_deliberately` | reorder held behind the lock, works unlocked | `test_ui_desk_keys.py::test_in_play_the_ears_remove_and_the_pedal_are_held_and_in_edit_they_work` | replaced | Play/Edit in place of the lock; the drag's call in test_a_drag_sends_what_the_old_racks_move_sends_and_one_undo_puts_it_back |
| `test_ui.py::test_an_added_plugin_is_unsaved_as_added_and_one_tap_undoes_it` | an add, and undo takes it out | `test_ui_desk_library.py::test_a_plugin_added_from_the_library_at_the_place_chosen_and_undo_takes_it_out` | replaced |  |
| `test_ui.py::test_a_removed_plugin_is_unsaved_as_removed_and_its_undo_brings_it_back_as_it_was` | a remove, and undo puts it back as it was | `test_ui_desk_keys.py::test_remove_works_on_a_plugin_on_or_off_and_one_undo_puts_it_back` | replaced |  |
| `test_ui.py::test_a_rig_that_is_down_looks_down` | a rig down looks off | `test_ui_desk.py::test_dark_when_off_and_the_agent_red_when_it_does_not_answer` | replaced | lamps dark |
| `test_ui.py::test_an_agent_that_stops_answering_is_said_within_a_poll` | the agent silent is said | `test_ui_desk.py::test_dark_when_off_and_the_agent_red_when_it_does_not_answer` | replaced | the Agent lamp red |
| `test_ui.py::test_the_stage_shows_the_agents_last_error` | last_error said | `test_ui_desk.py::test_each_fault_lights_its_own_lamp_red_with_its_words_in_the_title` | replaced | each fault's lamp and its words |
| `test_ui.py::test_a_crashed_child_is_on_both_screens_as_loudly_as_the_last_error[stage]` | a crashed child said loudly | `test_ui_desk.py::test_two_faults_on_one_lamp_are_counted_and_an_earlier_runs_crash_is_not_red` | replaced | one desk for both screens |
| `test_ui.py::test_a_crashed_child_is_on_both_screens_as_loudly_as_the_last_error[rack]` | as above | `test_ui_desk.py::test_two_faults_on_one_lamp_are_counted_and_an_earlier_runs_crash_is_not_red` | replaced |  |
| `test_ui.py::test_an_unwired_amp_is_said_on_its_card_and_with_the_problems` | amp not wired, in two words and its detail | `test_ui_desk.py::test_each_fault_lights_its_own_lamp_red_with_its_words_in_the_title` | replaced | its case: amp_wiring wired False lights the Amp lamp 'not wired' |
| `test_ui.py::test_on_stage_one_tap_bypasses_and_one_opens_the_knobs_lock_on` | a light live while locked | `test_ui_desk_rack.py::test_a_dial_and_a_light_are_live_in_play` | replaced | Play in place of the stage's lock |
| `test_ui.py::test_the_stage_fits_a_phone_and_every_target_takes_a_thumb` | targets a thumb at phone width | `test_ui_desk_phone.py::test_the_amp_its_panel_the_cuffs_and_the_pedals_popover_are_thumbs_too` | replaced | with test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names |
| `test_ui.py::test_a_refused_start_shows_the_agents_reason_and_nothing_starts` | a refused start said in the agent's words, nothing started | `test_ui_desk_rig.py::test_a_refused_start_says_what_to_do_through_the_agents_own_answer` | replaced |  |
| `test_ui.py::test_a_start_refused_for_plugins_missing_from_plugins_says_which_and_the_fix` | the plugins_refusal words | `test_ui_desk_rig.py::test_a_refused_start_says_what_is_wrong_and_what_to_do_with_the_agents_words_whole` | replaced | it builds its refusal from rig.plugins_refusal |
| `test_ui.py::test_stop_takes_a_confirm_because_it_cuts_the_sound` | Stop asks first | `test_ui_desk_rig.py::test_stop_asks_on_its_own_key_and_says_the_rig_only_in_its_title` | replaced |  |
| `test_ui.py::test_a_rig_is_started_from_the_picker_and_busy_is_shown_meanwhile` | a start from the list, busy meanwhile | `test_ui_desk_library.py::test_a_rigs_row_starts_or_switches_and_only_switch_asks` | replaced |  |
| `test_ui.py::test_on_stage_the_picker_is_usable_only_once_unlocked` | the rig picker held while locked | `test_ui_desk_library.py::test_play_holds_what_changes_files_or_the_rig_each_press_refused_and_nothing_sent` | replaced | Play holds a rig change |
| `test_ui.py::test_the_rack_shows_the_amp_with_its_model_faders_and_quality_not_on_one` | model, two level faders, quality not a fader | `test_ui_desk_amp.py::test_the_amps_unit_is_its_model_its_levels_and_a_light_that_only_shows` | replaced | quality in the panel: test_more_opens_the_amps_panel_its_model_notes_levels_and_quality |
| `test_ui.py::test_an_amp_fader_is_sent_to_carla_marked_unsaved_and_undone` | an amp level sent with the faders' call | `test_ui_desk_amp.py::test_the_amps_levels_turn_on_its_dials_with_the_old_faders_call_in_edit_and_in_play` | replaced |  |
| `test_ui.py::test_the_model_is_changed_only_unlocked_and_after_a_confirm_that_warns_of_the_cut` | a model change asks first, warning of the restart | `test_ui_desk_amp.py::test_a_model_loads_on_loads_second_press_with_the_old_pickers_call` | replaced | held in Play: test_the_amps_panel_loads_a_model_on_its_second_press_and_holds_it_in_play |
| `test_ui.py::test_amp_on_restarts_a_rig_started_with_no_amp_after_restart_and_says_what_up_warned` | Amp on restarts with the amp | `test_ui_desk_amp.py::test_amp_on_is_in_the_guitar_channels_panel_and_restarts_with_the_amp_on_its_second_press` | replaced |  |
| `test_ui.py::test_add_amp_gives_a_rig_whose_file_has_none_an_amp_after_restart` | Add amp writes the amp | `test_ui_desk_amp.py::test_add_amp_is_in_the_guitar_channels_panel_and_writes_the_amp_on_its_second_press` | replaced |  |
| `test_ui.py::test_on_stage_the_amp_is_its_model_and_output_level_and_only_unlocked` | the amp's model held while locked, its level live | `test_ui_desk_amp.py::test_play_follows_the_old_lock_dials_live_the_model_and_restarts_held` | replaced |  |
| `test_ui.py::test_save_as_writes_a_new_rig_which_becomes_the_running_one` | Save as writes a new rig which is then the one up | `test_ui_desk_library.py::test_rigs_switch_on_a_second_press_and_delete_save_as_and_revert_act_at_once` | replaced |  |
| `test_ui.py::test_the_stage_has_no_save` | the stage had no Save | `test_ui_desk_rig.py::test_play_holds_none_of_the_plate_and_stop_still_asks` | replaced | a contrast: the desk's Save is live in Play by design (PLAY_RULE) |
| `test_ui.py::test_record_and_stop_are_one_tap_each_and_work_locked` | Record and Stop one press each, locked too | `test_ui_desk_left.py::test_record_and_stop_work_in_play_and_in_edit` | replaced |  |
| `test_ui.py::test_why_recording_is_off_is_said_on_the_bar[<lambda>-was started from a v1 config]` | why nothing can be recorded | `test_ui_desk_left.py::test_where_nothing_can_be_recorded_the_well_says_it_once_and_the_key_is_held_with_why` | replaced | the well and the held key |
| `test_ui.py::test_why_recording_is_off_is_said_on_the_bar[<lambda>-the recorder is not answering]` | the recorder silent | `test_ui_desk_left.py::test_with_no_recorder_record_is_held_with_why_and_the_record_lamp_is_red` | replaced |  |
| `test_ui.py::test_the_stage_with_the_record_bar_still_fits_a_phone` | the phone's page with recording on it fits | `test_ui_desk_phone.py::test_nothing_moves_through_the_rig_down_and_up_recording_a_song_a_message_and_an_arm` | replaced |  |
| `test_ui.py::test_a_channels_input_is_changed_from_the_rack` | an input change written and shown | `test_ui_desk_mix.py::test_change_input_and_left_make_the_old_strips_calls` | replaced | the reload it offers: test_ui_desk_rest.py reload tests |
| `test_ui.py::test_the_stage_has_no_new_rig_and_no_channel_edits` | no new rig on the stage | `test_ui_desk_switch.py::test_the_new_rig_address_opens_the_rigs_tab_with_new_rigs_form_in_edit` | replaced | Play holds New rig's form; channel edits held in Play: test_ui_desk_mix.py::test_play_holds_the_faders_and_more_says_edit_first_and_mute_and_master_stay_live |
| `test_ui.py::test_after_an_edit_a_knob_turned_makes_the_offered_reload_refuse_until_told` | a reload over unsaved work refused until told | `test_ui_desk_rest.py::test_unsaved_work_is_asked_for_first_and_a_reload_the_agent_asks_about_arms_the_key_again` | replaced |  |

### Gaps for the owner

The desk draws no offers on its message line, so these old steps have no counterpart. Either the desk gains them, or the owner drops them. Section 4's "Feature gaps for the owner" groups these with the rest by feature:

- `test_ui_midi_assign.py::test_a_pedal_on_a_parameter_from_the_effects_row_offers_the_restart`: all but the last: the desk draws no offer on its line, so there is no Restart to press (GAP, flagged)
- `test_ui_midi_assign.py::test_a_pedal_on_a_channels_volume_from_its_strip`: from the channel panel: options, file, Pedals list. The desk's fader has no 'driven by pedal' for a volume pedal (its 'Pedal sets it' is a blend's: test_ui_desk_mix.py), so that line is not held (GAP, flagged)
- `test_ui_midi_assign.py::test_a_save_as_whose_file_waits_for_a_restart_says_so_and_offers_it`: Save as from the library's Rigs tab; the line and its title say so. No Restart offer on the desk (GAP, flagged)
- `test_ui_midi_assign.py::test_a_sweep_refused_for_unsaved_work_is_saved_then_assigned_and_the_restart_offered`: the refusal on the line, 'save first' in its title, nothing written; then Save (the desk's key) and assigning again writes it. Save & assign and the Restart offer are not on the desk (GAP, flagged)
- `test_ui_midi_assign.py::test_save_then_assign_waits_for_its_own_save_and_is_off_while_one_runs`: NO DESK COUNTERPART: the desk draws no offers on its line, so Save & assign cannot be pressed (saveThenAssign in app.js is unreachable from the desk). Flagged for the owner
- `test_ui_midi_assign.py::test_save_then_assign_assigns_nothing_when_its_save_is_refused`: NO DESK COUNTERPART, as above
- `test_ui_midi_assign.py::test_a_file_whose_map_waits_for_a_restart_offers_it_in_pedals`: NO DESK COUNTERPART: the desk's Pedals list does not say 'Not playing yet' (R.pedalBehind is not drawn on the desk) and there is no Restart offer. R.pedalBehind's words stay held by test_ui_midi_assign.py::test_the_link_and_the_maps_restart_as_rig_js_says_them. Flagged
- `test_ui.py::test_a_new_rig_is_made_from_the_pickers_screen_and_offered_to_switch_to`: the desk's result offers no Switch: the port switches from the Rigs row's two presses, and asserts the result has no Switch

## 2. Desk tests edited, and desk tests removed as contrasts

Desk tests were edited only where they referred to an old screen as a contrast. A desk test that compared the desk with the old rack now compares it with the old rack's values, recorded before the removal (`old_rack_values.py`, `RECORDED`). Those values were taken by running the same tests against the old page with a hook that wrote what the old rack sent and showed.

| desk test | change | reason |
|---|---|---|
| `test_ui_desk.py::test_the_old_screens_are_as_they_were_beside_it` | removed | it held that #rack and #stage still drew the old screens beside the desk; they are gone. What the old addresses do now is test_ui_desk_switch.py's (each old address opens the desk, with its meaning) |
| `test_ui_desk.py::test_play_and_edit_are_the_racks_lock_whichever_sets_it` | removed | it held the desk's mode and the rack's and stage's Lock buttons as one flag, set from either; there is no other Lock now. Play and Edit, kept in this browser, are test_ui_desk.py::test_edit_takes_two_presses_play_one_and_the_mode_is_kept_in_this_browser |
| `test_ui_desk.py::test_edit_first_is_not_kept_across_a_change_of_screen` | removed | it held that "Edit first" goes when the screen changes to the rack and back; there is no other screen to change to |
| `test_ui_desk.py::test_leaving_the_desk_does_not_answer_the_racks_question` | removed | it held that the desk's eight-second timer did not clear the rack's "Drop changes?"; the rack and its question are gone |
| `test_ui_desk.py::test_a_held_undo_is_let_go_when_undo_cannot_be_pressed` | edited | the lock was put on with the rack's Lock button ("where it is set today"); now with the desk's Play key. Everything it asserts is as it was |
| `test_ui_desk.py::test_nothing_moves_on_the_desk_in_any_state[harder,plain]` | edited | its "unlocked" state took the lock off on the rack and came back; that state and its helper unlocked() are removed. Edit set on the desk is still walked (modes(): "Edit, first press" and "Edit") |
| `test_ui_desk_keys.py::test_a_drag_sends_what_the_old_racks_move_sends_and_one_undo_puts_it_back` | edited | ran the old rack's Move twice beside the desk's drag and compared; the rack's half is now its recorded result (old_rack_values.py, recorded by this same test on the tree before the switch) and the desk's half is compared with it. Every desk assertion as it was |
| `test_ui_desk_keys.py::test_remove_sends_what_the_old_racks_remove_sends` | edited | as above: the rack's Remove recorded |
| `test_ui_desk_keys.py::test_the_pedal_key_opens_the_old_rows_panel_and_assigns_as_it_does` | edited | as above: the old badge's assignment recorded |
| `test_ui_desk_keys.py::test_a_panel_opened_on_one_screen_does_not_open_on_the_next` | removed | it held that a pedal panel opened on the desk was not open on the rack, and back; there is no rack |
| `test_ui_desk_panel.py::test_every_control_the_old_racks_open_row_shows_is_in_the_panel[plain,harder]` | edited | the open row's controls recorded (old_rack_values.py); the desk's compared with them. Dropped: the step that pressed the desk's All and went to #rack to see the old row's All unpressed (no old row) |
| `test_ui_desk_panel.py::test_each_control_in_the_panel_sends_what_the_old_racks_sends` | edited | the old row's POSTs and Sushi calls recorded; the desk's compared with them |
| `test_ui_desk_panel.py::test_the_pedal_settings_are_in_the_panel_and_assign_as_the_old_row_does` | edited | the old row's assignment recorded; the desk's compared with it |
| `test_ui_desk_panel.py::test_the_panel_closes_when_its_plugin_goes_or_the_view_changes[another_screen]` | removed | the cause went to #rack and back; there is no other screen. The other four causes stay |
| `test_ui_desk_panel.py::test_the_old_racks_open_row_does_not_open_the_panel` | removed | there is no old row |
| `test_ui_desk_rack.py::test_a_dial_and_a_light_send_what_the_old_rack_sends` | edited | the old rack's half recorded (old_rack_values.py); the desk's compared with it |
| `test_ui_desk_rack.py::test_a_plugins_own_bypass_is_not_drawn` | edited | dropped its last step, which went to #rack to see the old rack still draw BYPASS |
| `test_ui_desk_mix.py::test_the_faders_keys_send_what_the_old_strips_fader_sends` | edited | the old strip's half recorded (old_rack_values.py); keys_sent() lost its `old` branch |
| `test_ui_desk_mix.py::test_a_channels_panel_closes_when_its_channel_goes_or_the_rig_or_screen_changes[another_screen]` | removed | the cause went to #rack and back; there is no other screen. The other two causes stay |
| `test_ui_desk_left.py::test_record_and_stop_send_what_the_stages_record_bar_sends` | edited | the stage's half removed; the POSTs it compared both with were already written out in the test and stay |
| `test_ui_desk_left.py::test_the_rack_says_a_desk_next_in_its_own_words` | removed | it held the old rack's activity zone wording for a desk Next; its desk half ("Song 4 · electric-delay") is test_ui_desk_left.py::test_next_makes_the_call_pedal_c_makes_and_lands_where_c_does |
| `test_ui_desk_rig.py::test_start_stop_and_save_make_the_old_pages_calls` | edited | the rack's rig box half removed; the calls both were compared with were already written out (`expected`) and the desk is held to them |
| `test_ui_desk_rig.py::test_stop_arms_in_place_and_lets_go_by_time_escape_the_focus_and_the_screen` | edited | dropped the "screen changing" step (#rack and back); Escape, the focus, another arm and the eight seconds stay |
| `test_ui_desk_library.py::test_the_desks_revert_list_reads_the_running_rig_whatever_the_rack_left_open` | edited | the Revert list left read for electric_board is now the desk's own (Rigs tab opened, read, closed) in place of the rack's Revert…; the rest as it was |
| `test_ui_desk_rest.py::test_a_setting_changed_on_the_desk_is_the_old_pages_and_the_other_way_round` | edited | dropped the old foot line's half (it is never shown now); the settings kept over a reload are checked on the desk (on, random-eq, 30) |
| `test_ui_desk_rest.py::test_an_agents_restart_question_answered_after_the_panel_closed_is_not_kept_to_be_asked_unseen` | edited | dropped the visit to #rack that checked its zone had no question and offered Reload again; the desk's checks stay |
| `test_ui_desk_rest.py::test_an_armed_reload_is_let_go_by_escape_the_focus_another_arm_a_screen_change_play_and_the_file` | edited | dropped the "screen change" step (#rack and back); the other ways it is let go stay |
| `test_ui_desk_rest.py::test_unsaved_work_is_asked_for_first_and_a_reload_the_agent_asks_about_arms_the_key_again` | edited | dropped the visit to #rack that checked its zone had no question |
| `test_ui_desk_tabs.py::test_a_problem_dismissed_in_messages_is_hidden_on_the_old_rack_too_until_it_happens_again` | edited | the old rack's check that it hid the problem too is replaced by the desk loaded again (p.reload()) hiding it, kept in this browser |
| `test_ui_desk_tabs.py::test_dismissing_takes_not_read_takes_it_off_the_line_only_and_the_tab_still_says_not_read` | edited | dropped the visit to #rack that saw the old zone still say "Takes not read" |
| `test_ui_desk_tabs.py::test_a_stem_playing_stops_when_its_tab_stops_showing` | edited | dropped "the screen changed" (#rack) from the ways the tab stops showing; the other four stay |
| `test_ui_desk_phone.py::test_six_channels_tabs_wrap_into_rows_of_thumbs_and_turning_the_phone_lays_them_out_again` | not edited | failed once the old screens' 641 px listener went; the listener is kept in app.js (commit a5b281a) and the test passes unchanged |

## 3. Kept non-desk tests that were edited

| test | reason |
|---|---|
| `test_ui_visualiser.py::test_a_lost_context_stops_it_and_it_starts_afresh_once` | passing test that read the old foot line's note, hidden on the desk (html.on-desk): now reads the same words in Help's note, which the desk shows |
| `test_ui_visualiser.py::test_a_software_renderer_is_refused` | as above |
| `test_ui_visualiser.py::test_the_rigs_output_is_asked_for_heard_renewed_and_given_back` | as above |
| `test_ui_visualiser.py::test_a_lost_context_on_an_equaliser_look_is_as_on_butterchurn` | as above |
| `test_ui_visualiser.py::test_a_narrow_window_never_starts_it_and_has_no_line_about_it` | its second assert (the old foot line not visible) held on any width, since the foot line is never shown on the desk (html.on-desk), so it checked nothing. Now it checks the desk's own: the message line's title says nothing of the visualiser, and Help's note, opened, says "Only in a window at least 900 px wide." The first assert (refused under 900 px) is as it was |

## 4. Not migrated: old-page tests still in the tree, classified

These 354 tests drive the rack or the stage, which are gone. None is deleted: each is still in the tree and still failing. Each is classified here, by reading the desk test's asserts, not its name. A parametrised test's parameters share one class.

- **replaced**: a desk test already holds what it held; it is named. These can be removed with a section 1 row.
- **portable**: the desk does it, but no desk test holds it yet; the test needs rewriting against the desk.
- **gap**: the desk lacks the behaviour. The test and what it tests stay until the owner decides (PLAN.md section 3: "A test with no replacement stays, and so does the thing it tests").
- **dropped by design**: only where PLAN.md says so in so many words; the line is quoted.

| class | ids | functions |
|---|---|---|
| replaced | 122 | 99 |
| portable | 153 | 140 |
| gap | 61 | 43 |
| dropped by design | 18 | 18 |
| **total** | **354** | **300** |

### Feature gaps for the owner

Every gap above, grouped by what the player loses, with the three gaps removed in section 1 and the steps missing from its five "ported (part)" rows. Size is a rough guess at the work on the desk: S a day or less, M a few days, L a week or more.

| feature | what it does for the player | size | old tests that hold it |
|---|---|---|---|
| TAKENAME | Name a take before recording: a field prefilled with the agent's next name, typed over, checked against the naming rule before it is sent, and the take number always in view. | M | `test_ui.py::test_a_default_selected_whole_stays_selected_whole_when_a_longer_one_replaces_it`<br>`test_ui.py::test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[no 2D context]`<br>`test_ui.py::test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[the ruler has no width]`<br>`test_ui.py::test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[the ruler throws]`<br>`test_ui.py::test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[there is no ruler]`<br>`test_ui.py::test_a_name_the_rule_refuses_is_said_before_sending_and_a_reused_one_warns`<br>`test_ui.py::test_a_new_default_keeps_the_caret_the_player_placed`<br>`test_ui.py::test_a_press_into_the_untouched_field_leaves_the_default_selected_once_released[0]`<br>`test_ui.py::test_a_press_into_the_untouched_field_leaves_the_default_selected_once_released[250]`<br>`test_ui.py::test_an_emptied_field_goes_back_to_the_default`<br>`test_ui.py::test_an_untouched_field_follows_the_agent_through_midnight_and_a_rig_switch`<br>`test_ui.py::test_record_and_stop_do_not_move_between_a_press_and_its_release[bottom]`<br>`test_ui.py::test_record_and_stop_do_not_move_between_a_press_and_its_release[top]`<br>`test_ui.py::test_text_the_browser_enlarges_past_its_computed_size_is_measured_as_it_is_drawn`<br>`test_ui.py::test_the_line_under_the_field_follows_what_is_typed_and_the_field_is_left_alone`<br>`test_ui.py::test_the_take_name_is_prefilled_with_the_agents_default_which_record_uses`<br>`test_ui.py::test_the_take_number_is_always_on_the_page_whatever_the_rigs_name[1280-900]`<br>`test_ui.py::test_the_take_number_is_always_on_the_page_whatever_the_rigs_name[390-844]`<br>`test_ui.py::test_two_pages_show_the_same_next_name_and_each_gets_a_take_of_its_own`<br>`test_ui.py::test_typing_replaces_the_default_and_what_is_typed_is_kept_until_it_is_used`<br>`test_ui_tabs.py::test_the_take_name_on_the_stage_survives_a_pedal_and_a_tab_switch_on_the_rack` |
| OFFERS | Offers on the message line: a Restart, Save & drop or Switch button attached to a result, pressed from where the result is said. The desk says these things in words only. | L | `test_ui_mute_all.py::test_a_drop_refused_for_unsaved_work_offers_save_and_drop`<br>`test_ui_midi_assign.py::test_a_pedal_on_a_parameter_from_the_effects_row_offers_the_restart` (ported (part): the Restart offer)<br>`test_ui_midi_assign.py::test_a_save_as_whose_file_waits_for_a_restart_says_so_and_offers_it` (ported (part): the Restart offer)<br>`test_ui_midi_assign.py::test_a_sweep_refused_for_unsaved_work_is_saved_then_assigned_and_the_restart_offered` (ported (part): the Restart offer)<br>`test_ui.py::test_a_new_rig_is_made_from_the_pickers_screen_and_offered_to_switch_to` (ported (part): the Switch offer) |
| SAVEASSIGN | Save & assign: a pedal sweep refused for unsaved work saves the rig and then assigns, in one press, following only its own save. It was an offer, so it rides on OFFERS. | M | `test_ui_midi_assign.py::test_save_then_assign_waits_for_its_own_save_and_is_off_while_one_runs` (gap, removed in section 1)<br>`test_ui_midi_assign.py::test_save_then_assign_assigns_nothing_when_its_save_is_refused` (gap, removed in section 1)<br>`test_ui_midi_assign.py::test_a_sweep_refused_for_unsaved_work_is_saved_then_assigned_and_the_restart_offered` (ported (part): Save & assign) |
| BROKEN | The broken state: when Sushi or the amp has crashed or a start failed, a band at the foot says so with the fix (Start again, Stop) to press, without moving anything. | M | `test_ui_broken_meters.py::test_a_crashed_amp_is_broken_on_both_screens_with_its_fix_working_locked[rack]`<br>`test_ui_broken_meters.py::test_a_crashed_amp_is_broken_on_both_screens_with_its_fix_working_locked[stage]`<br>`test_ui_broken_meters.py::test_a_failed_start_is_broken_and_start_again_runs_it_once_more`<br>`test_ui_broken_meters.py::test_broken_coming_moves_nothing_on_the_page_and_sits_at_the_foot_in_view[rack-1280]`<br>`test_ui_broken_meters.py::test_broken_coming_moves_nothing_on_the_page_and_sits_at_the_foot_in_view[rack-390]`<br>`test_ui_broken_meters.py::test_broken_coming_moves_nothing_on_the_page_and_sits_at_the_foot_in_view[stage-390]`<br>`test_ui_broken_meters.py::test_broken_fits_a_phone_without_sideways_scroll`<br>`test_ui_broken_meters.py::test_stop_from_broken_asks_and_a_no_changes_nothing` |
| STEPS | The stage's half-dB step buttons on a volume: one press moves 0.5 dB, a hold repeats and always stops, and the master stops at 0 dB. | M | `test_ui_limiter.py::test_a_master_over_the_top_is_not_turned_down_by_a_step_up`<br>`test_ui_stage.py::test_a_held_step_button_repeats_at_a_steady_rate_and_stops_when_let_go`<br>`test_ui_stage.py::test_a_hold_keeps_the_visualiser_away_and_its_dismissal_steps_nothing`<br>`test_ui_stage.py::test_a_hold_stops_sending_however_the_press_is_lost[slid off the button]`<br>`test_ui_stage.py::test_a_hold_stops_sending_however_the_press_is_lost[the lock engaged]`<br>`test_ui_stage.py::test_a_hold_stops_sending_however_the_press_is_lost[the page hidden]`<br>`test_ui_stage.py::test_a_hold_stops_sending_however_the_press_is_lost[the region drawn again]`<br>`test_ui_stage.py::test_a_hold_stops_sending_however_the_press_is_lost[the window losing the focus]`<br>`test_ui_stage.py::test_a_hold_whose_release_is_never_heard_stops_at_six_db`<br>`test_ui_stage.py::test_a_step_button_moves_exactly_half_a_db_and_the_master_stops_at_0[1280]`<br>`test_ui_stage.py::test_a_step_button_moves_exactly_half_a_db_and_the_master_stops_at_0[320]`<br>`test_ui_stage.py::test_a_step_button_moves_exactly_half_a_db_and_the_master_stops_at_0[390]`<br>`test_ui_stage.py::test_on_a_master_over_its_top_plus_does_nothing_and_minus_goes_to_0[1280]`<br>`test_ui_stage.py::test_on_a_master_over_its_top_plus_does_nothing_and_minus_goes_to_0[320]`<br>`test_ui_stage.py::test_on_a_master_over_its_top_plus_does_nothing_and_minus_goes_to_0[390]` |
| ADDCHAN | Add channel to the running rig, new or copied from another rig's channel, with the reload it then offers. | M | `test_ui.py::test_a_channel_is_added_to_the_running_rig_and_a_reload_is_offered`<br>`test_ui_channel_load.py::test_a_channel_is_added_from_another_rigs_channel` |
| NOTPLAYING | Pedals says 'Not playing yet' for a pedal map the file has and the running rig does not, with Restart beside it. | S | `test_ui_midi_assign.py::test_a_file_whose_map_waits_for_a_restart_offers_it_in_pedals` (gap, removed in section 1) |
| DRIVENVOL | A volume fader with a pedal on it says 'driven by pedal' (the desk says 'Pedal sets it' only for a blend). | S | `test_ui_midi_assign.py::test_a_pedal_on_a_channels_volume_from_its_strip` (ported (part): 'driven by pedal') |
| BACK | Back: go to the song before in the setlist, and round from the first to the last. | S | `test_ui_song_band.py::test_back_and_leave_in_the_slim_row_keep_the_focus`<br>`test_ui_song_band.py::test_back_goes_to_the_song_before_and_round_from_the_first` |
| SETLISTDRAG | Drag a rig from the library into a gap in a setlist (the desk adds by its Add key at a chosen place). | S | `test_ui_setlists.py::test_a_drag_let_go_away_from_the_setlist_adds_nothing`<br>`test_ui_setlists.py::test_a_rig_dragged_from_the_library_lands_in_the_gap_and_undo_takes_it_out` |
| TABMARKS | A channel's tab is marked when its amp stops or its models cannot be listed, so a fault on a hidden channel shows. | S | `test_ui_tabs.py::test_an_amp_that_stops_is_said_on_its_tab_while_another_is_open`<br>`test_ui_tabs.py::test_an_amp_whose_models_cannot_be_listed_marks_its_tab` |
| MONOMARK | A plugin that turns the chain mono is marked mono on its unit in the rack. | S | `test_ui_knobs.py::test_a_copy_given_a_null_role_is_nowhere_and_its_plugin_is_marked_mono[rack]`<br>`test_ui_knobs.py::test_a_copy_given_a_null_role_is_nowhere_and_its_plugin_is_marked_mono[stage]`<br>`test_ui_knobs.py::test_a_mono_plugin_with_nothing_stereo_before_it_is_marked_mono_quietly` |
| TYPEDVOL | A volume half typed into a strip is kept and given back when the strips are drawn again. | S | `test_ui_knobs.py::test_a_half_typed_volume_is_given_back_when_the_strips_must_be_rebuilt`<br>`test_ui_knobs.py::test_a_half_typed_volume_survives_a_master_chain_change` |
| PHONEURL | The page says the address a phone can open, or that the agent listens on this machine only. | S | `test_ui_phone.py::test_the_rack_says_localhost_only_when_it_is`<br>`test_ui_phone.py::test_the_rack_shows_the_phones_url_when_the_agent_listens_on_the_network` |
| NOTMEASURED | The status says the rig is up and, beside it, that its sound is not measured, so up is never read as proof of sound (R.rigStatus's detail; the desk's Rig plate does not show it). | S | `test_ui.py::test_one_glance_says_which_rig_whether_it_is_up_and_what_is_not_measured` |

### The classification

**test_ui.py** (39)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_channel_is_added_to_the_running_rig_and_a_reload_is_offered` | gap | ADDCHAN |  |
| `test_a_default_selected_whole_stays_selected_whole_when_a_longer_one_replaces_it` | gap | TAKENAME |  |
| `test_a_down_rig_is_a_state_and_the_page_does_not_ask_it_for_anything` | portable |  | the desk's lamps and Rig plate with the rig down; /live not asked |
| `test_a_live_that_fails_while_the_rig_is_up_is_still_the_error_it_is` | portable |  | the Engine lamp red with Sushi's words while the rig is up |
| `test_a_load_update_leaves_the_lock_button_and_its_focus_alone` | portable |  | the Mode plate's key keeps the focus through Load plate updates |
| `test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[no 2D context]` | gap | TAKENAME |  |
| `test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[the ruler has no width]` | gap | TAKENAME |  |
| `test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[the ruler throws]` | gap | TAKENAME |  |
| `test_a_measure_that_cannot_be_made_shows_the_line_and_never_takes_the_page_down[there is no ruler]` | gap | TAKENAME |  |
| `test_a_mono_plugin_added_is_one_card_and_one_change_and_its_copy_is_not_shown` | portable |  | the desk's Plugins tab adds a mono plugin; its hidden copy is no unit |
| `test_a_name_the_rule_refuses_is_said_before_sending_and_a_reused_one_warns` | gap | TAKENAME |  |
| `test_a_name_the_rule_refuses_is_said_before_sending_and_a_taken_one_by_the_agent` | portable |  | the Rigs tab's Save as field |
| `test_a_new_default_keeps_the_caret_the_player_placed` | gap | TAKENAME |  |
| `test_a_page_opened_mid_take_shows_it_running` | portable |  | a second desk opened mid-take |
| `test_a_press_into_the_untouched_field_leaves_the_default_selected_once_released[0]` | gap | TAKENAME |  |
| `test_a_press_into_the_untouched_field_leaves_the_default_selected_once_released[250]` | gap | TAKENAME |  |
| `test_a_refusal_from_the_agent_is_shown_with_its_reason` | portable |  | a refused desk Save on the line |
| `test_a_save_after_an_add_and_a_remove_writes_them_and_nothing_is_unsaved` | portable |  | Save on the Rig plate after a desk add and remove; comments kept |
| `test_a_switch_made_by_restart_says_why` | portable |  | the line's title for a switch the agent made by restart |
| `test_a_switch_made_live_says_so` | replaced | `test_ui_desk_ported.py::test_a_new_rig_is_made_from_the_desks_form_and_offered_to_switch_to` | the line's title says the switch was live |
| `test_a_take_the_agent_refuses_shows_its_reason` | portable |  | a refused Record on the line |
| `test_after_a_save_a_change_is_unsaved_again_and_so_is_an_undo` | portable |  | desk Save's count and the desk Undo's title |
| `test_an_emptied_field_goes_back_to_the_default` | gap | TAKENAME |  |
| `test_an_untouched_field_follows_the_agent_through_midnight_and_a_rig_switch` | gap | TAKENAME |  |
| `test_one_glance_says_which_rig_whether_it_is_up_and_what_is_not_measured` | gap | NOTMEASURED | rig name and Up are the Rig plate's (test_ui_desk.py); "sound not measured" is not on the desk |
| `test_record_and_stop_do_not_move_between_a_press_and_its_release[bottom]` | gap | TAKENAME |  |
| `test_record_and_stop_do_not_move_between_a_press_and_its_release[top]` | gap | TAKENAME |  |
| `test_save_writes_the_running_rigs_file_in_place_and_says_it_is_not_committed` | portable |  | desk Save; the commit note in the line's title |
| `test_text_the_browser_enlarges_past_its_computed_size_is_measured_as_it_is_drawn` | gap | TAKENAME |  |
| `test_the_elapsed_time_ticks_and_follows_the_recorders_clock` | portable |  | the Record well's time |
| `test_the_line_under_the_field_follows_what_is_typed_and_the_field_is_left_alone` | gap | TAKENAME |  |
| `test_the_model_list_arriving_rebuilds_no_fader_under_the_hand` | portable |  | the amp unit's dials kept under a hand as /amp/models answers |
| `test_the_racks_empty_message_follows_the_rig_through_a_start_that_fails` | portable |  | the Rig plate's word through a start that fails |
| `test_the_take_name_is_prefilled_with_the_agents_default_which_record_uses` | gap | TAKENAME |  |
| `test_the_take_number_is_always_on_the_page_whatever_the_rigs_name[1280-900]` | gap | TAKENAME |  |
| `test_the_take_number_is_always_on_the_page_whatever_the_rigs_name[390-844]` | gap | TAKENAME |  |
| `test_the_updaters_stay_flat_as_the_amp_region_is_rebuilt` | portable |  | window.sushiRigUpdaters still exists; count them over the desk amp panel |
| `test_two_pages_show_the_same_next_name_and_each_gets_a_take_of_its_own` | gap | TAKENAME |  |
| `test_typing_replaces_the_default_and_what_is_typed_is_kept_until_it_is_used` | gap | TAKENAME |  |

**test_ui_activity.py** (18)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_change_from_another_page_is_said_as_made_elsewhere_and_ones_own_are_not` | portable |  |  |
| `test_a_question_is_answered_from_the_bar_for_the_strip_it_was_asked_for` | replaced | `test_ui_desk_mix.py::test_a_removal_the_agent_asks_about_arms_the_key_again_with_its_question` | the desk asks on the channel's own key (ASK) |
| `test_a_refusal_said_again_is_new_and_takes_its_own_time_and_place` | replaced | `test_ui_desk.py::test_the_message_line_says_the_newest_thing_and_keeps_all_of_it_for_its_title` |  |
| `test_a_result_gone_is_kept_in_the_past_list_with_its_time` | replaced | `test_ui_desk_tabs.py::test_a_long_message_is_read_whole_in_messages_and_kept_once_it_leaves_the_line` |  |
| `test_a_write_whose_answer_never_came_is_not_said_as_made_elsewhere` | portable |  |  |
| `test_an_open_question_is_the_one_place_for_its_offer` | dropped by design | PLAN.md section 2: (decisions table) 'One rule for "are you sure?" \| Yes: fewer questions'; step 11: "Stop confirms on the Stop button (#280.7)." (the question is asked on the key pressed, not in a bar) |  |
| `test_at_phone_width_the_top_is_two_rows_and_the_status_a_tap_away` | replaced | `test_ui_desk_phone.py::test_a_phone_gets_the_desk_stacked_with_what_is_played_first` |  |
| `test_on_a_laptop_the_rigs_name_and_state_are_never_cut[1280]` | portable |  | the Rig plate |
| `test_on_a_laptop_the_rigs_name_and_state_are_never_cut[1440]` | portable |  | the Rig plate |
| `test_on_a_phone_a_question_more_and_undo_are_one_row` | dropped by design | PLAN.md section 2: (decisions table) 'One rule for "are you sure?" \| Yes: fewer questions'; step 11: "Stop confirms on the Stop button (#280.7)." (the question is asked on the key pressed, not in a bar) |  |
| `test_on_a_phone_every_question_waiting_is_counted_and_its_strip_marked` | dropped by design | PLAN.md section 2: (decisions table) 'One rule for "are you sure?" \| Yes: fewer questions'; step 11: "Stop confirms on the Stop button (#280.7)." (the question is asked on the key pressed, not in a bar) |  |
| `test_results_beyond_the_bars_room_are_in_more_and_answerable_there` | replaced | `test_ui_desk_tabs.py::test_messages_are_listed_newest_first_each_whole_and_once` |  |
| `test_the_activity_stays_in_view_once_the_header_has_scrolled_away` | portable |  | the message line in view on the stacked desk |
| `test_the_focus_stays_on_yes_when_the_bar_is_drawn_again_and_enter_answers` | dropped by design | PLAN.md section 2: (decisions table) 'One rule for "are you sure?" \| Yes: fewer questions'; step 11: "Stop confirms on the Stop button (#280.7)." (the question is asked on the key pressed, not in a bar) | no Yes or No: the key asks and a second press answers |
| `test_the_pages_own_undo_is_never_said_as_made_elsewhere` | portable |  |  |
| `test_the_racks_top_is_status_then_controls_then_the_activity_with_undo` | replaced | `test_ui_desk.py::test_the_desk_is_its_own_screen_with_six_plates_and_three_empty_regions` |  |
| `test_the_stage_has_the_same_activity_zone_with_undo_and_stop_asked_there` | dropped by design | PLAN.md section 2: (decisions table) "The separate stage screen on a laptop \| Goes" |  |
| `test_the_status_is_no_control_on_a_laptop` | portable |  | the Status plate |

**test_ui_broken_meters.py** (17)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_crashed_amp_is_broken_on_both_screens_with_its_fix_working_locked[rack]` | gap | BROKEN | the Amp lamp is red (test_ui_desk.py); the fix is not offered |
| `test_a_crashed_amp_is_broken_on_both_screens_with_its_fix_working_locked[stage]` | gap | BROKEN | the Amp lamp is red (test_ui_desk.py); the fix is not offered |
| `test_a_failed_start_is_broken_and_start_again_runs_it_once_more` | gap | BROKEN |  |
| `test_a_read_that_fails_fades_the_meters_and_says_nothing` | portable |  |  |
| `test_a_takes_stem_plays_in_the_browsers_own_audio_and_saves` | replaced | `test_ui_desk_tabs.py::test_open_folder_and_the_takes_played_and_saved_from_the_takes_tab_in_play` |  |
| `test_broken_coming_moves_nothing_on_the_page_and_sits_at_the_foot_in_view[rack-1280]` | gap | BROKEN |  |
| `test_broken_coming_moves_nothing_on_the_page_and_sits_at_the_foot_in_view[rack-390]` | gap | BROKEN |  |
| `test_broken_coming_moves_nothing_on_the_page_and_sits_at_the_foot_in_view[stage-390]` | gap | BROKEN |  |
| `test_broken_fits_a_phone_without_sideways_scroll` | gap | BROKEN |  |
| `test_each_stem_has_a_meter_of_its_peak_and_hold_in_dbfs_and_a_clip_goes_red` | replaced | `test_ui_desk_left.py::test_the_meters_stand_in_the_well_one_a_stem_red_at_a_clip` |  |
| `test_stop_from_broken_asks_and_a_no_changes_nothing` | gap | BROKEN |  |
| `test_sushi_not_answering_is_broken` | replaced | `test_ui_desk.py::test_each_fault_lights_its_own_lamp_red_with_its_words_in_the_title` |  |
| `test_takes_not_read_is_said_in_the_activity_zone` | replaced | `test_ui_desk_tabs.py::test_the_takes_tab_says_its_folder_and_open_folder_only_works_on_this_machine` |  |
| `test_takes_on_the_rack_beside_the_folder` | replaced | `test_ui_desk_tabs.py::test_the_takes_tab_says_its_folder_and_open_folder_only_works_on_this_machine` |  |
| `test_the_meters_are_read_only_while_a_take_runs_on_the_stage_and_cost_nothing_after` | portable |  |  |
| `test_the_record_bar_says_the_hours_left_and_the_detail_on_hover` | replaced | `test_ui_desk_left.py::test_the_record_plate_says_its_state_once_and_its_key_is_record_or_stop` |  |
| `test_the_record_bar_with_meters_fits_a_phone_without_sideways_scroll` | replaced | `test_ui_desk_phone.py::test_nothing_moves_through_the_rig_down_and_up_recording_a_song_a_message_and_an_arm` |  |

**test_ui_channel_load.py** (8)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_channel_is_added_from_another_rigs_channel` | gap | ADDCHAN |  |
| `test_a_channel_is_loaded_with_its_rigs_amp_after_restart` | portable |  |  |
| `test_a_channel_of_another_rig_is_loaded_and_the_page_shows_its_plugins` | replaced | `test_ui_desk_mix.py::test_load_makes_the_old_strips_call` |  |
| `test_a_load_is_taken_back_by_the_one_undo_held_while_locked` | portable |  |  |
| `test_a_load_with_unsaved_work_offers_to_drop_it` | portable |  | asked on the key, as a removal is |
| `test_a_loads_answer_stays_with_its_channel_and_its_second_tap_goes_there` | portable |  |  |
| `test_a_waiting_loads_panel_stays_open_until_its_answer_is_seen` | portable |  |  |
| `test_the_picker_lists_every_rigs_channels_as_rig_slash_channel` | portable |  | the desk's picker offers spare / lead; that every rig's channels are listed is not held |

**test_ui_channel_remove.py** (11)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_channel_is_removed_after_remove_and_its_strip_goes` | replaced | `test_ui_desk_mix.py::test_remove_asks_on_its_own_key_and_a_second_press_removes` |  |
| `test_a_channel_not_yet_playing_is_said_as_removed_from_the_file` | portable |  |  |
| `test_a_load_and_a_removal_wait_for_each_other` | portable |  |  |
| `test_a_removal_is_taken_back_by_the_one_undo_held_while_locked` | portable |  |  |
| `test_a_removal_that_restarts_asks_restart_first` | replaced | `test_ui_desk_mix.py::test_a_removal_the_agent_asks_about_arms_the_key_again_with_its_question` |  |
| `test_a_removal_with_unsaved_work_offers_to_drop_it` | replaced | `test_ui_desk_mix.py::test_a_removal_the_agent_asks_about_arms_the_key_again_with_its_question` |  |
| `test_a_removal_written_and_not_switched_is_said_under_the_strips` | portable |  |  |
| `test_midi_controls_on_the_channel_are_named_and_dropped_on_the_second_tap` | replaced | `test_ui_desk_mix.py::test_midi_on_the_channel_is_named_and_dropped_on_the_armed_press` |  |
| `test_no_lets_the_channel_be` | replaced | `test_ui_desk_mix.py::test_remove_is_let_go_after_a_while_on_escape_and_when_the_focus_leaves` |  |
| `test_the_last_channel_is_not_offered` | replaced | `test_ui_desk_mix.py::test_the_channels_keys_say_what_they_do_and_remove_asks_on_its_own_key` |  |
| `test_what_a_removal_said_is_shown_under_its_own_rig_only` | portable |  |  |

**test_ui_knobs.py** (29)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_blended_faders_wheel_is_the_pages` | portable |  |  |
| `test_a_channel_a_blend_drives_says_so_and_does_not_fight_the_pedal` | replaced | `test_ui_desk_mix.py::test_a_fader_is_held_in_play_and_off_where_it_cannot_be_set` |  |
| `test_a_copy_given_a_null_role_is_nowhere_and_its_plugin_is_marked_mono[rack]` | gap | MONOMARK |  |
| `test_a_copy_given_a_null_role_is_nowhere_and_its_plugin_is_marked_mono[stage]` | gap | MONOMARK |  |
| `test_a_drag_holds_a_whole_number_for_a_little_further` | portable |  |  |
| `test_a_drag_of_n_pixels_moves_by_n_over_the_sweep_and_shift_by_a_tenth` | portable |  | the panel's knob (knob() in app.js) |
| `test_a_field_left_untouched_never_sends_its_stale_text` | portable |  |  |
| `test_a_focused_field_is_not_overwritten_by_a_poll` | portable |  |  |
| `test_a_half_typed_volume_is_given_back_when_the_strips_must_be_rebuilt` | gap | TYPEDVOL |  |
| `test_a_half_typed_volume_survives_a_master_chain_change` | gap | TYPEDVOL |  |
| `test_a_mono_plugin_with_nothing_stereo_before_it_is_marked_mono_quietly` | gap | MONOMARK |  |
| `test_a_scroll_down_the_rack_passes_over_knobs_and_a_rested_one_turns` | portable |  | wheelControl |
| `test_a_strips_fader_keeps_its_focus_and_element_through_a_busy_agent` | replaced | `test_ui_desk_mix.py::test_the_focus_stays_on_its_strip_through_redraws` |  |
| `test_a_value_is_typed_with_enter_escape_puts_it_back_and_nonsense_is_refused_in_place` | portable |  | the panel's value field |
| `test_a_wheel_over_a_knobs_label_or_text_is_the_pages` | portable |  |  |
| `test_at_phone_width_the_desk_stacks_strips_then_chains_then_files[a wider fallback font]` | replaced | `test_ui_desk_phone.py::test_a_phone_gets_the_desk_stacked_with_what_is_played_first` |  |
| `test_at_phone_width_the_desk_stacks_strips_then_chains_then_files[page fonts]` | replaced | `test_ui_desk_phone.py::test_a_phone_gets_the_desk_stacked_with_what_is_played_first` |  |
| `test_at_phone_width_the_header_is_as_tall_whatever_its_tiles_read[a wider fallback font]` | replaced | `test_ui_desk_phone.py::test_nothing_moves_on_the_stacked_desk_in_any_state` |  |
| `test_at_phone_width_the_header_is_as_tall_whatever_its_tiles_read[page fonts]` | replaced | `test_ui_desk_phone.py::test_nothing_moves_on_the_stacked_desk_in_any_state` |  |
| `test_nothing_comes_or_goes_or_moves_when_values_change` | replaced | `test_ui_desk_rack.py::test_nothing_moves_on_the_rack_in_any_state` |  |
| `test_revert_is_refused_with_unsaved_work_and_allowed_dropping_it` | replaced | `test_ui_desk_library.py::test_revert_acts_at_once_and_the_agents_question_over_unsaved_work_arms_its_key` |  |
| `test_the_amp_fader_takes_a_typed_value_and_the_wheel` | portable |  | the amp panel's levels |
| `test_the_inputs_say_why_for_a_v1_run_and_new_rig_is_there` | portable |  |  |
| `test_the_inputs_say_why_with_no_rig_and_new_rig_is_there` | portable |  |  |
| `test_the_keys_step_and_go_to_the_ends` | portable |  |  |
| `test_the_master_and_each_channels_volume_work_on_the_stage_once_unlocked` | replaced | `test_ui_desk_mix.py::test_play_holds_the_faders_and_more_says_edit_first_and_mute_and_master_stay_live` |  |
| `test_the_master_volume_is_on_the_racks_header_and_saved_as_the_masters_level` | replaced | `test_ui_desk.py::test_master_sets_the_masters_level_as_the_racks_does` |  |
| `test_the_rack_is_a_mixing_desk_strips_left_chains_middle_files_right` | replaced | `test_ui_desk.py::test_the_desk_is_its_own_screen_with_six_plates_and_three_empty_regions` |  |
| `test_the_wheel_steps_a_knob_a_notch_at_a_time_and_only_scrolls_it` | portable |  |  |

**test_ui_library.py** (28)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_drawer_open_across_a_switch_adds_nothing_to_the_rig_switched_to` | portable |  |  |
| `test_a_drawer_opened_while_health_does_not_answer_says_why_and_takes_the_rig_that_comes_back` | portable |  |  |
| `test_a_locked_line_goes_when_the_page_is_unlocked` | dropped by design | PLAN.md section 1: "Play and Edit replace the lock and the separate stage screen." | no lock; Play's own line: test_ui_desk.py::test_a_press_play_holds_stays_in_place_unlit_and_the_line_says_so |
| `test_a_mono_plugin_comes_with_its_hidden_copy_and_its_remove_takes_both` | portable |  |  |
| `test_a_plugin_the_agent_refuses_says_its_reason_in_place_and_sushi_is_not_touched` | portable |  |  |
| `test_a_remove_refused_while_health_does_not_answer_ends_and_can_be_tried_again` | portable |  |  |
| `test_an_add_a_move_and_a_remove_from_the_page_are_saved_with_the_files_comments` | portable |  |  |
| `test_an_add_answered_while_health_does_not_answer_ends_on_its_own_rig` | portable |  |  |
| `test_an_add_from_the_drawer_lands_in_its_place_and_no_other_row_is_rebuilt` | replaced | `test_ui_desk_library.py::test_a_plugin_added_from_the_library_at_the_place_chosen_and_undo_takes_it_out` |  |
| `test_an_add_in_flight_across_a_switch_is_said_as_the_rig_it_was_sent_to` | portable |  |  |
| `test_an_add_over_the_cpu_budget_is_refused_in_place_with_the_load_measured` | portable |  |  |
| `test_an_add_refused_while_health_does_not_answer_says_so_and_frees_its_name` | portable |  |  |
| `test_another_device_adding_and_removing_moves_nothing_in_the_open_drawer` | portable |  |  |
| `test_another_devices_add_and_remove_keep_a_drag_under_way_and_rebuild_no_row` | portable |  |  |
| `test_at_a_phones_width_the_drawer_is_a_sheet_over_the_page_with_no_sideways_scroll[320]` | replaced | `test_ui_desk_phone.py::test_the_panel_opens_over_the_whole_column_its_tabs_in_rows_and_every_target_a_thumb` |  |
| `test_at_a_phones_width_the_drawer_is_a_sheet_over_the_page_with_no_sideways_scroll[390]` | replaced | `test_ui_desk_phone.py::test_the_panel_opens_over_the_whole_column_its_tabs_in_rows_and_every_target_a_thumb` |  |
| `test_each_place_sends_its_after_and_the_start_sends_first_through_the_page` | replaced | `test_ui_desk_library.py::test_a_plugins_place_and_its_add` |  |
| `test_locked_the_drawer_opens_to_browse_and_adding_and_removing_are_refused_in_place` | replaced | `test_ui_desk_library.py::test_add_closes_its_plugins_in_play_and_is_held_again_once_closed` |  |
| `test_moves_work_on_every_unit_shown_and_never_part_a_mono_plugin_from_its_copy` | portable |  |  |
| `test_the_collapse_warning_is_shown_before_a_mono_plugin_follows_a_stereo_one` | portable |  | the desk's word "Narrows" and its title |
| `test_the_drawer_keeps_the_focus_and_escape_closes_it_from_anywhere` | replaced | `test_ui_desk_tabs.py::test_each_part_opens_its_tab_by_pointer_and_keyboard_and_escape_gives_the_focus_back` |  |
| `test_the_drawer_lists_the_library_by_kind_and_the_search_narrows_it_in_place` | replaced | `test_ui_desk_library.py::test_a_plugin_added_from_the_library_at_the_place_chosen_and_undo_takes_it_out` |  |
| `test_the_focus_goes_somewhere_sensible_when_what_it_came_from_has_gone` | replaced | `test_ui_desk_panel.py::test_the_focus_in_a_panel_whose_plugin_goes_lands_on_the_racks_tab` |  |
| `test_the_open_drawer_turns_its_adds_off_while_the_rig_restarts_and_stays_off_for_the_new_run` | portable |  |  |
| `test_the_same_plugin_added_at_once_from_two_pages_is_named_again_not_refused` | portable |  |  |
| `test_the_same_plugin_added_twice_at_once_from_one_page_is_named_twice` | portable |  |  |
| `test_undo_takes_an_add_out_with_its_copy_and_puts_a_remove_back_with_its_settings` | portable |  |  |
| `test_with_no_rig_running_the_library_can_be_browsed_and_nothing_added` | portable |  |  |

**test_ui_limiter.py** (2)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_master_over_the_top_is_not_turned_down_by_a_step_up` | gap | STEPS |  |
| `test_the_master_tab_shows_the_limiter_and_the_master_fader_stops_at_unity` | portable |  | the desk's Master tab |

**test_ui_mute_all.py** (14)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_drop_refused_for_unsaved_work_offers_save_and_drop` | gap | OFFERS |  |
| `test_a_drop_refused_while_the_agent_is_busy_says_so_and_writes_nothing` | portable |  |  |
| `test_a_master_muted_beside_the_state_file_shows_muted_and_unmute_works` | portable |  |  |
| `test_a_refused_mute_is_said_in_the_activity_zone` | portable |  | on the message line |
| `test_a_rig_whose_file_maps_c_says_old_line_and_drop_takes_the_line_out_with_undo` | replaced | `test_ui_desk_tabs.py::test_drop_is_held_in_play_as_every_pedal_edit_and_the_list_says_why_it_is_empty` |  |
| `test_c_and_d_are_shown_disabled_in_a_badges_select_with_the_reason` | portable |  | the desk's pedal popover |
| `test_d_mutes_and_the_stage_says_so_everywhere_at_a_glance_and_unmute_works_locked` | replaced | `test_ui_desk.py::test_mute_mutes_the_master_and_lights_red_and_unmute_brings_it_back` |  |
| `test_muted_holds_across_a_reload_of_the_page` | portable |  |  |
| `test_old_line_and_its_drop_fit_a_phone` | portable |  |  |
| `test_pedals_shows_c_next_and_d_mute_all_each_on_every_rig` | replaced | `test_ui_desk_tabs.py::test_the_pedals_list_lights_what_is_heard_and_drop_is_held_in_play_then_works_with_undo` |  |
| `test_the_muted_rack_fits_a_phone` | replaced | `test_ui_desk_phone.py::test_mute_is_in_the_band_and_works_with_the_panel_open` |  |
| `test_the_muted_stage_fits_a_phone` | replaced | `test_ui_desk_phone.py::test_mute_is_in_the_band_and_works_with_the_panel_open` |  |
| `test_the_pages_mute_all_mutes_and_is_no_undo_step` | portable |  |  |
| `test_the_rack_says_muted_in_its_status_master_activity_and_band` | replaced | `test_ui_desk.py::test_mute_mutes_the_master_and_lights_red_and_unmute_brings_it_back` |  |

**test_ui_pedal_blend.py** (8)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_blend_assigned_from_one_strip_shows_on_both` | portable |  |  |
| `test_a_blend_with_unsaved_work_plays_at_once_and_asks_for_no_save` | portable |  |  |
| `test_a_second_driver_is_refused_by_the_agent_and_said_in_a_few_words` | portable |  |  |
| `test_at_phone_width_the_blend_row_fits` | replaced | `test_ui_desk_phone.py::test_the_amp_its_panel_the_cuffs_and_the_pedals_popover_are_thumbs_too` |  |
| `test_from_the_toe_strip_the_control_is_changed_and_taken_off` | portable |  |  |
| `test_locked_the_row_shows_the_blend_and_assigns_nothing` | replaced | `test_ui_desk_keys.py::test_in_play_the_ears_remove_and_the_pedal_are_held_by_the_one_rule` |  |
| `test_swap_turns_the_blend_round_and_none_takes_it_off` | portable |  |  |
| `test_the_one_undo_takes_back_a_swap_then_the_blend` | portable |  |  |

**test_ui_phone.py** (2)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_the_rack_says_localhost_only_when_it_is` | gap | PHONEURL |  |
| `test_the_rack_shows_the_phones_url_when_the_agent_listens_on_the_network` | gap | PHONEURL |  |

**test_ui_reload.py** (6)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_channel_moves_up_from_its_strip_and_the_reload_says_restart` | replaced | `test_ui_desk_mix.py::test_change_input_and_left_make_the_old_strips_calls` |  |
| `test_a_hand_edit_is_file_changed_and_reload_plays_it_live` | replaced | `test_ui_desk_rest.py::test_reload_in_the_panel_plays_a_live_change_at_once_with_the_old_call` |  |
| `test_a_reload_with_unsaved_work_offers_to_drop_it` | replaced | `test_ui_desk_rest.py::test_unsaved_work_is_asked_for_first_and_a_reload_the_agent_asks_about_arms_the_key_again` |  |
| `test_a_yes_given_after_the_lock_came_on_is_refused_in_the_bar` | replaced | `test_ui_desk_rest.py::test_play_closes_reloads_panel_and_its_more_is_held_so_nothing_is_sent` |  |
| `test_an_edits_reload_goes_once_the_file_is_what_plays_again` | portable |  |  |
| `test_file_changed_that_restarts_asks_first_and_no_leaves_it` | replaced | `test_ui_desk_rest.py::test_a_reload_that_restarts_asks_on_its_key_and_the_second_press_restarts` |  |

**test_ui_rig_box.py** (11)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_at_phone_width_the_box_keeps_a_thumbs_height_and_fits[320]` | replaced | `test_ui_desk_phone.py::test_the_panel_spans_the_window_its_keys_one_row_sideways_and_a_rigs_keys_beside_its_name` |  |
| `test_at_phone_width_the_box_keeps_a_thumbs_height_and_fits[390]` | replaced | `test_ui_desk_phone.py::test_the_panel_spans_the_window_its_keys_one_row_sideways_and_a_rigs_keys_beside_its_name` |  |
| `test_locked_new_rig_opens_the_new_rig_screen` | replaced | `test_ui_desk_switch.py::test_the_new_rig_address_opens_the_rigs_tab_with_new_rigs_form_in_edit` | the address opens the form in Edit; Play holds New rig |
| `test_locked_revert_lists_its_points_in_the_box_and_one_tap_reverts` | replaced | `test_ui_desk_library.py::test_revert_acts_at_once_and_the_agents_question_over_unsaved_work_arms_its_key` |  |
| `test_locked_save_as_opens_its_form_in_the_box_and_writes_a_new_rig` | replaced | `test_ui_desk_library.py::test_rigs_switch_on_a_second_press_and_delete_save_as_and_revert_act_at_once` |  |
| `test_locked_save_writes_the_file_and_says_so_in_the_activity_bar` | replaced | `test_ui_desk_rig.py::test_play_holds_none_of_the_plate_and_stop_still_asks` |  |
| `test_locked_stop_still_asks_stop_and_stops` | replaced | `test_ui_desk_rig.py::test_play_holds_none_of_the_plate_and_stop_still_asks` |  |
| `test_on_a_laptop_the_five_are_in_view_without_scrolling_with_a_dozen_rigs[1280x800]` | portable |  | the Rigs tab's keys in view with a dozen rigs |
| `test_on_a_laptop_the_five_are_in_view_without_scrolling_with_a_dozen_rigs[1440x900]` | portable |  | the Rigs tab's keys in view with a dozen rigs |
| `test_start_and_switch_are_in_the_box_as_one_word_each` | replaced | `test_ui_desk_library.py::test_a_rigs_row_starts_or_switches_and_only_switch_asks` |  |
| `test_the_box_is_at_the_top_of_rigs_with_the_five_in_order_and_no_save_heading` | dropped by design | PLAN.md step 10: "Start, Switch, Save as, Revert, New rig and Delete live with the rigs." | the box is gone; each rig's keys sit with it in the Rigs tab |

**test_ui_setlists.py** (19)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_deleted_rig_is_missing_from_the_setlist_and_its_delete_names_the_setlists` | portable |  |  |
| `test_a_drag_let_go_away_from_the_setlist_adds_nothing` | gap | SETLISTDRAG |  |
| `test_a_new_setlist_needs_just_a_name_and_undo_removes_it` | replaced | `test_ui_desk_library.py::test_setlist_edits_new_and_delete_act_at_once_and_undo_takes_them_back` |  |
| `test_a_read_from_before_a_delete_does_not_open_the_setlist_deleted` | portable |  |  |
| `test_a_rig_dragged_from_the_library_lands_in_the_gap_and_undo_takes_it_out` | gap | SETLISTDRAG | the desk adds a rig by its Add key; see on_a_phone_a_rig_goes_in_by_add_at_the_place_chosen |
| `test_a_setlist_edits_undo_is_held_while_locked` | replaced | `test_ui_desk.py::test_undo_works_in_play_and_the_step_it_would_take_back_is_held_as_what_it_takes_back` |  |
| `test_a_setlist_is_deleted_from_more_and_undo_brings_it_back` | replaced | `test_ui_desk_library.py::test_setlist_edits_new_and_delete_act_at_once_and_undo_takes_them_back` |  |
| `test_an_edit_made_before_c_moved_on_is_refused_and_the_song_stays_where_c_put_it` | portable |  |  |
| `test_an_edit_right_after_an_undo_is_refused_not_made_on_the_list_undone` | portable |  |  |
| `test_escape_in_the_new_setlist_name_closes_the_form_not_the_docked_library` | portable |  |  |
| `test_locked_no_edit_is_offered_but_play_is` | replaced | `test_ui_desk_library.py::test_play_holds_what_changes_files_or_the_rig_each_press_refused_and_nothing_sent` |  |
| `test_on_a_phone_a_rig_goes_in_by_add_at_the_place_chosen` | portable |  |  |
| `test_play_from_the_song_chosen_then_leave_keeps_the_rig_and_neither_is_an_undo_step` | portable |  |  |
| `test_songs_reorder_by_grip_and_by_arrows_and_go_by_cross_each_one_undo` | portable |  | the desk's up, down and remove keys (the grip is a SETLISTDRAG gap) |
| `test_the_added_tag_leaves_a_song_the_list_changed_under` | portable |  |  |
| `test_the_library_from_a_chain_has_its_plugins_and_a_rigs_tab_beside_them` | replaced | `test_ui_desk_tabs.py::test_the_panels_seven_tabs_and_the_three_new_openers` |  |
| `test_the_playing_setlist_edited_unlocked_keeps_its_song_current` | portable |  |  |
| `test_the_playing_song_removed_from_a_run_of_one_rig_makes_the_next_song_current` | portable |  |  |
| `test_the_rig_column_switches_to_setlists_and_shows_the_songs` | replaced | `test_ui_desk_library.py::test_a_setlists_own_keys_and_its_choices_in_words` |  |

**test_ui_song_band.py** (24)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_song_tapped_after_a_hand_reorder_is_refused_then_the_list_is_read_again` | portable |  |  |
| `test_a_song_tapped_after_a_leave_or_a_play_elsewhere_is_refused_and_nothing_switches[another played]` | portable |  | a song's Go in the Setlists tab |
| `test_a_song_tapped_after_a_leave_or_a_play_elsewhere_is_refused_and_nothing_switches[left]` | portable |  | a song's Go in the Setlists tab |
| `test_back_and_leave_in_the_slim_row_keep_the_focus` | gap | BACK | Leave's half is portable to the Setlists tab's Leave |
| `test_back_goes_to_the_song_before_and_round_from_the_first` | gap | BACK |  |
| `test_c_skips_a_missing_song_and_goes_round_from_the_last` | replaced | `test_ui_desk_left.py::test_next_makes_the_call_pedal_c_makes_and_lands_where_c_does` |  |
| `test_leave_keeps_the_rig_and_takes_the_band_away[list]` | portable |  | the Setlists tab's Leave and the Song plate |
| `test_leave_keeps_the_rig_and_takes_the_band_away[row]` | portable |  | the Setlists tab's Leave and the Song plate |
| `test_locked_the_band_says_n_of_n_the_song_and_c_next_and_c_moves_it` | replaced | `test_ui_desk_left.py::test_the_song_plate_is_the_band_laid_out_one_way_and_next_is_cs` |  |
| `test_locking_closes_the_songs_and_takes_back_and_leave_away` | dropped by design | PLAN.md section 2: (decisions table) "Picking a song in Play \| Allowed, with a second press when it switches rig" | songs are picked in Play on the desk |
| `test_muted_by_d_with_the_tuner_unmute_is_whole_on_a_phone[320]` | portable |  | the Mute plate muted by D, at phone width |
| `test_muted_by_d_with_the_tuner_unmute_is_whole_on_a_phone[390]` | portable |  | the Mute plate muted by D, at phone width |
| `test_muted_the_song_band_sits_between_the_muted_band_and_the_big_tuner_and_neither_hides_the_other[1280-900]` | replaced | `test_ui_desk_left.py::test_nothing_moves_in_the_left_column_in_any_state` | the desk's plates are fixed; mute is the Mute plate |
| `test_muted_the_song_band_sits_between_the_muted_band_and_the_big_tuner_and_neither_hides_the_other[390-844]` | replaced | `test_ui_desk_left.py::test_nothing_moves_in_the_left_column_in_any_state` | the desk's plates are fixed; mute is the Mute plate |
| `test_reopened_the_list_shows_nothing_to_tap_until_it_is_read_again` | portable |  |  |
| `test_the_band_fits_the_stage_at_each_width_one_line_and_every_target_takes_a_thumb[False-1280]` | replaced | `test_ui_desk_left.py::test_no_key_in_the_column_is_cut_in_any_state` |  |
| `test_the_band_fits_the_stage_at_each_width_one_line_and_every_target_takes_a_thumb[False-320]` | replaced | `test_ui_desk_left.py::test_no_key_in_the_column_is_cut_in_any_state` |  |
| `test_the_band_fits_the_stage_at_each_width_one_line_and_every_target_takes_a_thumb[False-390]` | replaced | `test_ui_desk_left.py::test_no_key_in_the_column_is_cut_in_any_state` |  |
| `test_the_band_fits_the_stage_at_each_width_one_line_and_every_target_takes_a_thumb[True-1280]` | replaced | `test_ui_desk_left.py::test_no_key_in_the_column_is_cut_in_any_state` |  |
| `test_the_band_fits_the_stage_at_each_width_one_line_and_every_target_takes_a_thumb[True-320]` | replaced | `test_ui_desk_left.py::test_no_key_in_the_column_is_cut_in_any_state` |  |
| `test_the_band_fits_the_stage_at_each_width_one_line_and_every_target_takes_a_thumb[True-390]` | replaced | `test_ui_desk_left.py::test_no_key_in_the_column_is_cut_in_any_state` |  |
| `test_unlocked_the_songs_open_and_any_is_played_from_them` | replaced | `test_ui_desk_library.py::test_the_song_plate_opens_the_setlist_playing_and_go_on_another_plays_it_at_once` |  |
| `test_with_no_setlist_playing_there_is_no_band_and_the_stage_is_as_before[1280]` | replaced | `test_ui_desk_left.py::test_with_no_setlist_the_song_plate_says_so_and_next_is_held_with_why` |  |
| `test_with_no_setlist_playing_there_is_no_band_and_the_stage_is_as_before[390]` | replaced | `test_ui_desk_left.py::test_with_no_setlist_the_song_plate_says_so_and_next_is_held_with_why` |  |

**test_ui_stage.py** (32)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_held_step_button_repeats_at_a_steady_rate_and_stops_when_let_go` | gap | STEPS |  |
| `test_a_hold_keeps_the_visualiser_away_and_its_dismissal_steps_nothing` | gap | STEPS |  |
| `test_a_hold_stops_sending_however_the_press_is_lost[slid off the button]` | gap | STEPS |  |
| `test_a_hold_stops_sending_however_the_press_is_lost[the lock engaged]` | gap | STEPS |  |
| `test_a_hold_stops_sending_however_the_press_is_lost[the page hidden]` | gap | STEPS |  |
| `test_a_hold_stops_sending_however_the_press_is_lost[the region drawn again]` | gap | STEPS |  |
| `test_a_hold_stops_sending_however_the_press_is_lost[the window losing the focus]` | gap | STEPS |  |
| `test_a_hold_whose_release_is_never_heard_stops_at_six_db` | gap | STEPS |  |
| `test_a_step_button_moves_exactly_half_a_db_and_the_master_stops_at_0[1280]` | gap | STEPS |  |
| `test_a_step_button_moves_exactly_half_a_db_and_the_master_stops_at_0[320]` | gap | STEPS |  |
| `test_a_step_button_moves_exactly_half_a_db_and_the_master_stops_at_0[390]` | gap | STEPS |  |
| `test_a_switch_from_the_dropdown_refused_for_plugins_missing_says_which_and_the_fix` | portable |  | a switch from the Rigs row refused with rig.plugins_refusal |
| `test_from_the_stage_a_down_rig_is_chosen_and_started_and_stop_still_asks` | replaced | `test_ui_desk_rig.py::test_start_starts_the_rig_kept_at_once_and_with_none_opens_the_rigs_never_a_disabled_choose` |  |
| `test_locked_no_stage_volume_takes_a_drag_tap_wheel_key_typed_value_or_step[1280]` | replaced | `test_ui_desk_mix.py::test_play_holds_the_faders_and_more_says_edit_first_and_mute_and_master_stay_live` | Play holds the faders, as the lock held the stage's volumes |
| `test_locked_no_stage_volume_takes_a_drag_tap_wheel_key_typed_value_or_step[320]` | replaced | `test_ui_desk_mix.py::test_play_holds_the_faders_and_more_says_edit_first_and_mute_and_master_stay_live` | Play holds the faders, as the lock held the stage's volumes |
| `test_locked_no_stage_volume_takes_a_drag_tap_wheel_key_typed_value_or_step[390]` | replaced | `test_ui_desk_mix.py::test_play_holds_the_faders_and_more_says_edit_first_and_mute_and_master_stay_live` | Play holds the faders, as the lock held the stage's volumes |
| `test_on_a_master_over_its_top_plus_does_nothing_and_minus_goes_to_0[1280]` | gap | STEPS |  |
| `test_on_a_master_over_its_top_plus_does_nothing_and_minus_goes_to_0[320]` | gap | STEPS |  |
| `test_on_a_master_over_its_top_plus_does_nothing_and_minus_goes_to_0[390]` | gap | STEPS |  |
| `test_on_a_small_phone_the_header_is_no_taller_and_the_channels_are_on_the_first_screen[False]` | portable |  | the stacked desk at 320x568 |
| `test_on_a_small_phone_the_header_is_no_taller_and_the_channels_are_on_the_first_screen[True]` | portable |  | the stacked desk at 320x568 |
| `test_the_dropdown_is_off_while_locked_and_switches_rigs_once_unlocked[1280]` | replaced | `test_ui_desk_library.py::test_play_holds_what_changes_files_or_the_rig_each_press_refused_and_nothing_sent` | Play holds a rig change; the Rigs row switches in Edit |
| `test_the_dropdown_is_off_while_locked_and_switches_rigs_once_unlocked[320]` | replaced | `test_ui_desk_library.py::test_play_holds_what_changes_files_or_the_rig_each_press_refused_and_nothing_sent` | Play holds a rig change; the Rigs row switches in Edit |
| `test_the_dropdown_is_off_while_locked_and_switches_rigs_once_unlocked[390]` | replaced | `test_ui_desk_library.py::test_play_holds_what_changes_files_or_the_rig_each_press_refused_and_nothing_sent` | Play holds a rig change; the Rigs row switches in Edit |
| `test_the_lock_engaged_mid_drag_stops_the_fader_sending` | portable |  | Play pressed during a desk fader drag |
| `test_the_stage_does_not_scroll_sideways_and_every_target_takes_a_thumb[False-1280]` | replaced | `test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names` |  |
| `test_the_stage_does_not_scroll_sideways_and_every_target_takes_a_thumb[False-320]` | replaced | `test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names` |  |
| `test_the_stage_does_not_scroll_sideways_and_every_target_takes_a_thumb[False-390]` | replaced | `test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names` |  |
| `test_the_stage_does_not_scroll_sideways_and_every_target_takes_a_thumb[True-1280]` | replaced | `test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names` |  |
| `test_the_stage_does_not_scroll_sideways_and_every_target_takes_a_thumb[True-320]` | replaced | `test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names` |  |
| `test_the_stage_does_not_scroll_sideways_and_every_target_takes_a_thumb[True-390]` | replaced | `test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names` |  |
| `test_while_a_switch_runs_the_dropdown_is_off_and_says_what_is_running` | portable |  | the Rigs rows' keys while a switch runs |

**test_ui_tabs.py** (59)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_bypass_from_a_pedal_or_another_device_minimises_the_row_on_every_page` | dropped by design | PLAN.md section 1: "Nothing moves. No control changes place or size with state, and a test holds that." | as above |
| `test_a_bypassed_plugin_is_a_slim_row_its_name_its_switch_and_its_mono_badge` | dropped by design | PLAN.md section 1: "Nothing moves. No control changes place or size with state, and a test holds that." | the desk fades an off unit in place: test_ui_desk_rack.py::test_a_light_switched_elsewhere_is_shown_and_the_unit_fades |
| `test_a_cards_all_shows_what_its_profile_hides_and_hides_it_again` | portable |  | the panel's All |
| `test_a_channel_that_leaves_the_rig_leaves_its_tab_for_the_first` | portable |  |  |
| `test_a_drag_and_a_typed_value_survive_a_plugin_added_and_one_moved_from_elsewhere` | portable |  |  |
| `test_a_drag_ends_cleanly_when_its_pointer_is_lost_and_a_reorder_keeps_the_dragged_row` | portable |  |  |
| `test_a_drag_survives_a_plugin_added_and_moved_while_their_plugins_are_read_slowly` | portable |  |  |
| `test_a_fader_drag_and_the_save_as_name_survive_a_pedal_and_a_tab_switch` | portable |  |  |
| `test_a_failed_live_keeps_the_amp_card_where_it_is_and_a_drag_on_its_fader` | portable |  |  |
| `test_a_half_typed_value_survives_a_pedal_a_tab_switch_elsewhere_and_its_neighbours_resizing` | portable |  | the panel's value field |
| `test_a_knob_drag_survives_a_tab_switch_elsewhere_a_pedal_and_its_neighbours_resizing` | portable |  | a desk dial drag through another page's tab switch and a pedal |
| `test_a_knob_focused_before_its_profile_arrives_keeps_the_focus_and_turns` | replaced | `test_ui_desk_rack.py::test_the_dials_wait_for_the_profiles_and_are_drawn_once` | the desk holds the chain until the profiles answer, so nothing is focused before them |
| `test_a_log_trimmed_past_the_rig_switch_is_no_switch` | portable |  |  |
| `test_a_minimised_row_is_tapped_open_without_switching_it_on_and_closes_with_its_tab` | dropped by design | PLAN.md section 1: "Nothing moves. No control changes place or size with state, and a test holds that." | as above; a unit's other controls open in the panel |
| `test_a_pedals_bypass_moves_the_focus_from_what_it_hides_to_the_rows_name` | dropped by design | PLAN.md section 1: "Nothing moves. No control changes place or size with state, and a test holds that." | a pedal's bypass hides nothing on the desk |
| `test_a_plugin_added_moved_or_removed_lands_in_its_own_tab` | portable |  |  |
| `test_a_profile_arriving_under_a_drag_waits_for_the_drag_to_end` | portable |  |  |
| `test_a_refusal_and_a_crash_are_seen_whatever_tab_is_open` | replaced | `test_ui_desk.py::test_each_fault_lights_its_own_lamp_red_with_its_words_in_the_title` | the lamps do not depend on the tab |
| `test_a_rig_of_one_channel_still_has_its_tab_and_master` | portable |  |  |
| `test_a_rig_that_is_down_has_no_tabs_and_says_so` | dropped by design | PLAN.md section 1: "Nothing moves. No control changes place or size with state, and a test holds that." | the desk keeps the tabs while no rig is loaded: test_ui_desk_phone.py::test_what_a_rig_laid_out_is_kept_while_none_is_loaded |
| `test_a_rig_with_no_amp_says_so_in_the_first_channels_tab` | replaced | `test_ui_desk_amp.py::test_a_rig_with_no_amp_is_offered_one_in_the_guitar_channels_panel` |  |
| `test_a_row_being_dragged_or_typed_in_stays_open_when_a_pedal_bypasses_it` | dropped by design | PLAN.md section 1: "Nothing moves. No control changes place or size with state, and a test holds that." | no unit closes on the desk |
| `test_a_row_rebuilt_gives_the_focus_back_to_the_same_control[overdrive row, a move button]` | portable |  |  |
| `test_a_row_rebuilt_gives_the_focus_back_to_the_same_control[overdrive row, a value field]` | portable |  |  |
| `test_a_row_rebuilt_gives_the_focus_back_to_the_same_control[overdrive row, the dial]` | portable |  |  |
| `test_a_row_rebuilt_gives_the_focus_back_to_the_same_control[overdrive row, the name]` | portable |  |  |
| `test_a_row_rebuilt_gives_the_focus_back_to_the_same_control[overdrive row, the switch]` | portable |  |  |
| `test_a_row_rebuilt_gives_the_focus_back_to_the_same_control[slim row, the name]` | portable |  |  |
| `test_a_row_rebuilt_gives_the_focus_back_to_the_same_control[slim row, the switch]` | portable |  |  |
| `test_a_strip_opens_its_tab_and_the_open_tabs_strip_is_marked` | portable |  | a desk strip opening its tab, if the desk marks it |
| `test_a_switch_after_the_agent_restarted_is_read_as_another_rig` | portable |  |  |
| `test_a_v1_run_has_a_tab_per_track_and_no_master` | portable |  |  |
| `test_an_amp_that_stops_is_said_on_its_tab_while_another_is_open` | gap | TABMARKS | the Amp lamp says it; the tab is not marked |
| `test_an_amp_whose_models_cannot_be_listed_marks_its_tab` | gap | TABMARKS |  |
| `test_another_rig_takes_no_input_from_the_rig_before_while_its_plugins_are_read` | replaced | `test_ui_desk_rack.py::test_a_switch_to_another_rig_draws_its_chain_once_with_its_plugins` |  |
| `test_as_shipped_the_overdrive_has_no_all_since_its_profile_hides_only_its_own_bypass` | portable |  |  |
| `test_at_phone_width_long_channels_tabs_do_not_make_the_page_scroll_sideways[320-a wider fallback font]` | replaced | `test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names` |  |
| `test_at_phone_width_long_channels_tabs_do_not_make_the_page_scroll_sideways[320-page fonts]` | replaced | `test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names` |  |
| `test_at_phone_width_long_channels_tabs_do_not_make_the_page_scroll_sideways[390-a wider fallback font]` | replaced | `test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names` |  |
| `test_at_phone_width_long_channels_tabs_do_not_make_the_page_scroll_sideways[390-page fonts]` | replaced | `test_ui_desk_phone.py::test_nothing_scrolls_sideways_with_one_four_or_six_channels_and_long_names` |  |
| `test_each_tab_shows_its_own_chain_and_nothing_of_another` | replaced | `test_ui_desk_rack.py::test_the_rack_shows_the_open_chain_as_units_and_a_tab_per_channel_and_master` |  |
| `test_nothing_moves_on_a_poll_and_a_row_changes_size_only_with_its_bypass_or_a_tap` | dropped by design | PLAN.md section 1: "Nothing moves. No control changes place or size with state, and a test holds that." | the desk's own: test_ui_desk_rack.py::test_nothing_moves_on_the_rack_in_any_state |
| `test_nothing_moves_when_what_places_the_amp_arrives_late[answered in time]` | portable |  |  |
| `test_nothing_moves_when_what_places_the_amp_arrives_late[answered past the wait]` | portable |  |  |
| `test_on_guitar_vocal_the_guitars_tab_has_the_amp_and_its_chain_and_the_vocals_its_own` | replaced | `test_ui_desk_amp.py::test_the_amp_is_pinned_at_the_head_of_the_guitars_chain_as_a_unit_like_the_others` |  |
| `test_one_unread_log_is_no_switch` | portable |  |  |
| `test_switching_a_plugin_off_minimises_it_and_on_opens_it_in_its_place` | dropped by design | PLAN.md section 1: "Nothing moves. No control changes place or size with state, and a test holds that." | as above |
| `test_the_amps_tab_is_kept_for_the_run_when_the_rack_is_left_and_come_back_to` | dropped by design | PLAN.md step 14: "`#desk` becomes the page. The old rack, stage and New rig screens go" | there is no other screen to leave the rack for |
| `test_the_amps_tab_is_the_running_rigs_and_moves_only_with_the_run` | replaced | `test_ui_desk_amp.py::test_the_amp_is_pinned_on_the_guitars_tab_where_it_is_not_the_first` |  |
| `test_the_amps_tab_waits_for_the_new_runs_own_tabs` | portable |  |  |
| `test_the_first_chain_is_drawn_with_its_profiles_so_its_rows_are_final` | replaced | `test_ui_desk_rack.py::test_the_dials_wait_for_the_profiles_and_are_drawn_once` |  |
| `test_the_open_tab_is_remembered_in_this_browser_for_this_rig` | portable |  |  |
| `test_the_page_works_with_no_storage_and_remembers_nothing` | replaced | `test_ui_desk_rig.py::test_with_storage_refusing_the_rig_is_kept_for_the_pages_life_only` |  |
| `test_the_plugins_names_arriving_late_change_a_rows_text_and_nothing_else` | portable |  |  |
| `test_the_tabs_are_a_tablist_the_arrows_move_and_the_panel_is_named_by_its_tab` | portable |  | the desk rack's tablist and arrow keys |
| `test_the_tabs_stay_while_a_command_runs_as_the_strips_do` | portable |  |  |
| `test_the_take_name_on_the_stage_survives_a_pedal_and_a_tab_switch_on_the_rack` | gap | TAKENAME |  |
| `test_the_updaters_stay_flat_as_tabs_are_chosen_and_rows_opened` | portable |  |  |
| `test_undo_save_and_the_unsaved_count_are_as_they_were_whatever_tab_is_open` | portable |  |  |

**test_ui_takes.py** (8)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_broken_take_is_flagged_when_it_stops` | portable |  |  |
| `test_a_phone_sees_the_takes_folder_and_no_open_button` | replaced | `test_ui_desk_tabs.py::test_from_a_phone_open_folder_stays_in_its_place_off_and_says_why` |  |
| `test_a_stop_says_the_take_its_folder_and_its_verdict` | portable |  |  |
| `test_a_whole_takes_result_goes_after_15_s_and_a_broken_ones_stays` | portable |  |  |
| `test_neither_screen_asks_for_the_takes` | portable |  |  |
| `test_open_folder_opens_the_takes_folder_on_this_machine` | replaced | `test_ui_desk_tabs.py::test_open_folder_and_the_takes_played_and_saved_from_the_takes_tab_in_play` |  |
| `test_open_folder_with_no_opener_installed_says_so_and_stays` | portable |  | the agent's Not opened on the desk's line |
| `test_the_rack_names_the_takes_folder_and_lists_no_takes` | replaced | `test_ui_desk_tabs.py::test_the_takes_tab_says_its_folder_and_open_folder_only_works_on_this_machine` |  |

**test_ui_undo.py** (19)

| id | class | replacement, or the line that drops it, or the feature | note |
|---|---|---|---|
| `test_a_pedal_moved_off_what_it_did_asks_nothing_and_undo_puts_it_back` | portable |  |  |
| `test_a_restart_asks_one_word_with_yes_and_no` | replaced | `test_ui_desk_rest.py::test_a_reload_that_restarts_asks_on_its_key_and_the_second_press_restarts` |  |
| `test_a_revert_is_one_tap_and_undo_puts_the_file_back` | replaced | `test_ui_desk_library.py::test_rigs_switch_on_a_second_press_and_delete_save_as_and_revert_act_at_once` |  |
| `test_a_revert_point_that_would_restart_sushi_asks_restart_first` | portable |  |  |
| `test_an_undo_that_would_drop_unsaved_work_asks_drop_changes_first` | replaced | `test_ui_desk.py::test_where_undo_must_ask_its_key_asks_and_a_second_press_answers` |  |
| `test_locked_a_knob_is_undone` | replaced | `test_ui_desk.py::test_undo_works_in_play_and_the_step_it_would_take_back_is_held_as_what_it_takes_back` |  |
| `test_locked_a_structural_live_edit_is_held_too` | replaced | `test_ui_desk.py::test_undo_works_in_play_and_the_step_it_would_take_back_is_held_as_what_it_takes_back` |  |
| `test_locked_the_button_holds_what_the_lock_holds_and_lets_the_rest_through` | replaced | `test_ui_desk.py::test_undo_works_in_play_and_the_step_it_would_take_back_is_held_as_what_it_takes_back` |  |
| `test_on_the_stage_a_press_before_the_page_reads_its_change_waits_and_takes_it_back` | replaced | `test_ui_desk_rest.py::test_undo_pressed_before_the_page_reads_its_own_change_waits_and_takes_that_back` |  |
| `test_on_the_stage_a_stale_press_that_finds_a_racks_step_says_so` | replaced | `test_ui_desk_rest.py::test_a_stale_press_never_undoes_another_devices_change_it_never_showed` |  |
| `test_on_the_stage_the_button_is_there_and_for_live_edits` | dropped by design | PLAN.md section 2: (decisions table) "The separate stage screen on a laptop \| Goes" | the one Undo is the desk's, in Play too |
| `test_stop_asks_one_word_with_yes_and_no` | replaced | `test_ui_desk_rig.py::test_stop_asks_on_its_own_key_and_says_the_rig_only_in_its_title` | the desk asks on Stop's own key (ASK) |
| `test_the_button_undoes_a_knob` | replaced | `test_ui_desk.py::test_undo_takes_back_the_last_change_and_says_so_on_the_line` |  |
| `test_the_button_undoes_a_plugin_removal_and_remove_takes_no_confirm` | replaced | `test_ui_desk_keys.py::test_remove_works_on_a_plugin_on_or_off_and_one_undo_puts_it_back` |  |
| `test_the_button_undoes_a_rig_delete_and_delete_takes_no_confirm` | replaced | `test_ui_desk_library.py::test_rigs_switch_on_a_second_press_and_delete_save_as_and_revert_act_at_once` |  |
| `test_the_button_undoes_a_save_over_the_file` | portable |  |  |
| `test_the_history_survives_a_reload` | portable |  |  |
| `test_the_old_undo_controls_are_gone` | replaced | `test_ui_desk.py::test_undo_asks_on_its_own_key_and_the_line_only_tells` |  |
| `test_what_cannot_be_undone_says_so_in_the_title_and_the_next_press_goes_on` | portable |  |  |
