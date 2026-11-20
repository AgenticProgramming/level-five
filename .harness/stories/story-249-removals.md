# story-249: the tests removed, and the premise checks that move

Part of story-249's plan, committed beside .harness/stories/story-249.yaml and read with it. The
criteria, in the standard's words: 1, it only guards wording a past story already removed, unless
that wording is a rule an agent tends to drift back toward; 2, another test asserts the same
behaviour at the same point and fails in every case this one does; 3, it can no longer fail; 4, it
tests the behaviour of a test helper; 5, it tests another test, reading its source, running it, or
checking what it asserts, names or holds. A control named beside a test goes with it and is
recorded under criterion 4: it exercises that test's check on planted input and backs nothing once
the check goes.

Each entry under Removed reads: the test, its criterion, why, and the controls that go with it.

## Removed

### tests/test_a_brief_is_not_only_a_defect.py

- `test_severity_is_no_longer_defined_by_what_happens_if_this_is_left_alone` — criterion 1 — story-098 removed the clause

### tests/test_a_brief_is_titled_for_its_end_state.py

- `test_the_shipped_documents_are_the_ones_these_assertions_read` — criterion 3 — every file it checks is read at import, and its set comparison restates the constant's own definition

### tests/test_a_brief_names_its_area.py

- `test_every_unusable_case_has_a_name_its_drop_is_expected_to_carry` — criterion 4 — tests two constant tables of this module; a missing name fails the drop test with a KeyError
- `test_this_story_left_the_filing_module_alone` — criterion 3 — It asserts conftest.story_diff over this module's own story range is empty for orchestration/story_brief.py — with its control `test_the_same_comparison_tells_an_edited_module_apart`

### tests/test_a_briefs_evidence_follows_its_opening.py

- `test_no_document_carries_a_clause_this_story_superseded` — criterion 1 — story-185 removed the three clauses; the placement rule itself is held by test_no_document_places_the_evidence_in_the_opening
- `test_the_texts_the_repair_was_brought_to_are_unchanged` — criterion 3 — compares story-185's own commits — with its control `test_the_same_diff_reports_a_path_this_story_did_change`

### tests/test_a_completed_run_says_what_became_of_its_findings.py

- `test_each_text_this_story_brings_into_line_says_the_new_rule_instead` — in part: only its checks of the docstrings of tests in tests/test_correction_pass.py and tests/test_repair_pass.py go (criterion 5: they check what other tests state); its checks of shipped text stay
- `test_no_shipped_source_or_contract_says_the_event_stream_is_the_whole` — criterion 1 — story-213 removed the claim that the event stream is where a developer meets the findings — with its controls `test_the_reading_reports_neither_half_of_the_claim_on_its_own`, `test_the_reading_ends_a_sentence_however_it_ends`
- `test_the_checked_definition_is_the_same_one_with_a_check_between_them` — criterion 4 — It checks the fixture premise of CHECKED_WORKFLOW
- `test_the_clause_reading_keeps_a_ground_carrying_the_separator_whole` — criterion 4 — tests this module's named_in reader; a reader that split wrongly fails the tests that read real reports through it
- `test_the_definition_declares_the_inspection_and_both_allowances_together` — criterion 4 — It checks the fixture premise of this module's WORKFLOW
- `test_the_event_kinds_this_module_looks_for_are_kinds_the_history_declares` — criterion 4 — It checks this module's event-kind constants against the history enum
- `test_the_reading_finds_the_claim_however_its_halves_are_spelled` — criterion 1 — It is a control of the same going sweep (2628)
- `test_the_reading_reports_the_superseded_sentence_where_it_is_planted` — criterion 1 — It is the planted control of the C1 sweep 2628 and of 2637's absence half, so it goes with them
- `test_the_unroutable_shapes_really_are_ones_this_definition_refuses` — criterion 4 — It checks the fixture premise of UNROUTABLE

### tests/test_a_completed_story_is_inspected.py

- `test_the_fixture_declares_no_inspection_so_this_module_is_the_second_case` — criterion 4 — tests the module's WORKFLOW fixture; the inspection tests that use it fail if it declares one, and the shipped half is held by tests/test_shipped_workflow_is_valid.py::test_every_shipped_definition_inspects_before_the_stage_that_judges
- `test_the_fixture_declares_the_documents_it_says_it_does` — criterion 4 — tests the module's build_target and declaring helpers; the tests that use them fail if a declaration does not arrive
- `test_the_listing_helpers_name_no_longer_explains_the_scope_as_the_index` — criterion 1 — story-148 renamed _tracked to _held

### tests/test_a_control_is_decided_by_its_subject.py

- `test_a_plant_that_goes_back_through_the_reading_it_vouches_for_is_left` — criterion 5 — The sound/vacuous pair over built sources (honesty:4685 makes the same pair); its vacuous half is 281's cut form again
- `test_each_benign_source_is_unreported_and_its_near_neighbour_is_not` — criterion 5 — Tests that honesty's planted_assertions leaves seven built benign sources alone - precision of another module's helper on built input; its reported halves repeat 281's plants, and honesty:4745 holds its own benign set
- `test_each_repaired_control_is_decided_by_the_reading_it_protects` — criterion 5 — Reads three named tests (test_opportunistic_sweep.py::test_the_search_for_the_retired_sentence_can_find_it, test_a_run_stands_on_its_branch_first.py::test_the_comparison_names_the_branch_and_no_longer_names_head, test_turn_ending_instructions.py::test_the_placement_check_reports_a_rendering_without_the_sentence) for what decides their assertions
- `test_each_repaired_control_still_asserts_what_a_check_decides` — criterion 5 — Reads the same three named tests' source for an assert and their reading names
- `test_every_claim_here_about_the_scan_is_made_by_calling_the_scan` — criterion 5 — Reads this module's own call graph
- `test_every_module_under_tests_is_unreported` — criterion 2 — runs honesty's planted_assertions over the same modules as tests/test_baseline_honesty.py::test_no_module_under_tests_asserts_the_phrase_it_planted — with its control `test_the_same_sweep_reports_a_directory_that_carries_a_planted_control`
- `test_no_commit_sha_is_written_into_the_module_holding_the_rule` — criterion 5 — Reads one named test module (test_baseline_honesty.py) for sha-shaped strings
- `test_no_existing_rules_vocabulary_was_changed` — criterion 5 — Compares eight constants of test_baseline_honesty.py at story-206's baseline with today's
- `test_no_existing_scan_was_widened_by_this_story` — criterion 5 — Compares named functions of test_baseline_honesty.py at story-206's baseline with today's text (a test module read through history)
- `test_no_scan_in_that_module_draws_its_enforcement_from_another` — criterion 5 — Reads test_baseline_honesty.py's scan functions for calls to one another (honesty:4752 asserts the same of itself)
- `test_the_call_graph_reading_finds_a_test_that_never_calls_the_scan` — criterion 4 — Tests the reaches helper on built sources (control for 1083)
- `test_the_comment_block_above_the_rule_states_why_it_is_its_own_rule` — criterion 5 — Reads three phrases out of test_baseline_honesty.py's comment block
- `test_the_comparison_above_can_tell_two_sources_apart` — criterion 5 — Control for 984 over the same named module at two revisions
- `test_the_delivered_companion_establishes_the_glob_found_modules` — criterion 5 — Reads test_baseline_honesty.py's source to find its glob companion test (:4643)
- `test_the_delivered_live_assertion_globs_and_compares_against_nothing` — criterion 5 — Reads test_baseline_honesty.py's source to check how its live test (:4627) finds modules and what it compares against
- `test_the_interpreter_shape_is_outside_the_rule_and_the_prose_says_so` — criterion 5 — Precision of the scan on a built source plus two phrases read out of test_baseline_honesty.py's comment block, which honesty:4790 asserts itself
- `test_the_module_docstring_accounts_for_the_new_rule_and_keeps_disclaiming` — criterion 5 — Reads test_baseline_honesty.py's module docstring for four phrases
- `test_the_only_sha_here_is_the_one_the_reading_above_is_shown_finding` — criterion 5 — Reads this module's own source for sha-shaped strings and literal revision= arguments
- `test_the_planted_value_reaches_the_reading_however_it_is_handed_over` — criterion 5 — Precision of the scan's clause on built sources (keyword and needle-first handing); its removed-call halves repeat 281's cut form
- `test_the_reading_above_finds_an_assertion_decided_by_its_own_plant` — criterion 4 — Tests the asserts_not_reaching helper on built sources (control for 863/877)
- `test_the_reading_for_a_git_spawn_finds_one_when_it_is_there` — criterion 4 — Tests the calls_reaching_git helper on a built source (control for 604)
- `test_the_reading_for_a_pinned_sha_finds_one_when_it_is_there` — criterion 4 — Tests the module's hex_revisions helper on a built string (control for 559/565)
- `test_the_reading_of_a_register_finds_one_when_it_is_there` — criterion 4 — Tests the register_constants helper on a built source
- `test_the_reading_of_that_block_is_confined_to_this_rules_own_block` — criterion 5 — Control for 912, again over test_baseline_honesty.py's source
- `test_the_reading_of_the_docstring_goes_red_when_the_paragraph_is_cut` — criterion 5 — Control for 946 over test_baseline_honesty.py's source
- `test_the_recovered_text_really_is_the_text_before_the_repair` — criterion 5 — Reads three named test modules (test_a_merge_closes_the_brief.py, test_a_question_to_the_developer_is_about_consequences.py, test_the_assist_agent_files_a_brief.py) now and at a revision searched out of history
- `test_the_removal_above_takes_out_the_call_and_nothing_else` — criterion 5 — Checks this module's helper without_the_call_to_the_real_check against tests/test_mutation_controls.py's text
- `test_the_revision_is_the_one_before_the_repair_for_every_one_of_them` — criterion 5 — The same three named test modules at one searched revision
- `test_the_scan_reports_each_control_before_its_repair_and_not_after` — criterion 5 — Runs the scan over the same three named test modules at a past revision and now; it checks named modules, and their "now" half repeats 625
- `test_the_scan_reports_no_site_in_the_repaired_modules` — criterion 2 — tests/test_baseline_honesty.py::test_no_module_under_tests_asserts_the_phrase_it_planted runs the same scan over every module, these three included
- `test_the_scan_takes_a_source_and_a_module_and_returns_flag_records` — criterion 5 — Reads test_baseline_honesty.py's source for five scans' signatures and checks the Flag fields planted_assertions returns on a built source - the interface of another test module
- `test_the_sound_control_of_the_same_written_shape_is_left_alone` — criterion 5 — Runs the scan over one named test module (tests/test_mutation_controls.py) and over it with its with-block cut; tests/test_baseline_honesty.py:4837 makes the same pair over the same module
- `test_the_sweep_over_an_empty_directory_reports_nothing_either` — criterion 3 — sweeps a directory that is always empty
- `test_this_module_reaches_the_history_only_through_the_shared_readers` — criterion 5 — Reads this module's own source for git spawns and resolver calls

### tests/test_a_failed_board_read_is_tried_again.py

- `test_the_sweep_of_board_calls_still_finds_every_subcommand` — criterion 5 — Its stated job is to keep another module's parametrization from shrinking: it holds tests/test_filed_query.py's PROJECT_SUBCOMMANDS (the source of BOARD_CALLS) to the typed list THE_BOARD_SUBCOMMANDS and checks the shipped scripts still spell those calls literally so that sweep can read them
- `test_this_module_launches_a_copy_the_way_the_suite_launches_the_shipped_one` — criterion 4 — compares two test helpers; the one test using a_command_line fails if it is wrong

### tests/test_a_finding_a_source_settles_is_repaired_under_a_recorded_decision.py

- `test_the_assistant_the_writing_stages_and_both_workflows_are_untouched` — criterion 3 — compares story-219's own commits — with its control `test_the_same_comparison_tells_an_edited_path_apart`
- `test_the_completion_reports_rendering_is_what_it_was` — criterion 3 — reads story-219's own commits — with its control `test_the_rendering_comparison_reports_a_function_that_moved`
- `test_the_fixture_declares_a_repair_pass_on_the_stage_its_inspection_judges` — criterion 4 — tests the module's built fixture; the runs that use it exercise each premise

### tests/test_a_finding_is_reported_fixed_exactly_when_a_check_fixed_it.py

- `test_no_shipped_text_states_the_superseded_rule` — criterion 1 — story-221 removed the superseded filing sentences; none came back — with its control `test_the_reading_reports_each_superseded_sentence_planted_back`
- `test_the_completion_reports_layout_and_decisions_are_what_they_were` — criterion 3 — reads three functions at story-221's own two commits — with its control `test_the_rendering_comparison_reports_a_function_that_moved`
- `test_the_history_schemas_declare_the_kinds_and_fields_they_declared` — criterion 3 — reads both schemas at story-221's own two commits — with its control `test_the_shape_comparison_reports_a_kind_added`
- `test_the_prompts_the_rules_the_filing_and_the_brief_are_untouched` — criterion 3 — compares story-221's own two commits — with its control `test_the_same_comparison_tells_an_edited_path_apart`

### tests/test_a_finding_missing_only_its_workflow_is_filed.py

- `test_the_fixture_names_two_different_workflows_the_harness_defines` — criterion 4 — It checks this module's CONFIGURED, NAMED_BY_THE_FINDING, UNDEFINED_WORKFLOW and WORKFLOW constants

### tests/test_a_gap_in_the_storys_own_code_is_finished_under_a_recorded_decision.py

- `test_the_code_the_story_builds_on_is_what_the_cases_rest_on` — criterion 4 — tests the module's own difflib helpers and text constants; the comparisons with the coordinator's reading fail if they are wrong

### tests/test_a_kind_missing_from_the_list_is_tried_as_an_old_name.py

- `test_the_coined_kind_is_one_the_fixture_list_does_not_account_for` — criterion 4 — tests the module's own constants and fixture list; the recognition cases fail if the premise breaks

### tests/test_a_merge_closes_the_brief.py

- `test_the_block_reader_stops_at_the_end_of_the_block` — criterion 4 — tests the module's block_under helper on text the test wrote; its users fail if it returns nothing
- `test_this_module_is_declared_where_a_live_artifact_reader_must_be` — criterion 5 — It reads its own source with test_baseline_honesty's live_artifact_reads helper and checks its own entry in that module's DECLARED_LIVE_ARTIFACT_READERS

### tests/test_a_planned_story_is_published_onto_its_item.py

- `test_the_bounds_the_process_group_tests_rest_on_are_ordered` — criterion 4 — It orders this module's own timing constants, like test_filed_query.py:505
- `test_the_publish_reading_leaves_out_a_status_move_and_keeps_a_publish` — criterion 4 — It tests the publishes_asked helper on questions it builds
- `test_the_ways_a_publish_can_fail_are_the_ways_a_target_is_built_for` — criterion 4 — tests the module's failing_targets builder; a missing way fails the parametrized cases

### tests/test_a_question_to_the_developer_is_about_consequences.py

- `test_the_layer_carries_a_worked_pair_with_both_halves` — criterion 2 — tests/test_every_story_and_brief_opens_in_plain_english.py::test_the_entry_adds_no_example_block_and_the_pair_still_holds makes the same assertion and more
- `test_the_layer_identifies_no_agent_by_role` — criterion 2 — tests/test_every_story_and_brief_opens_in_plain_english.py::test_the_entry_is_about_the_act_and_names_no_agent_by_role makes the same assertion with the same reader
- `test_the_pair_is_the_layers_own_and_not_something_this_module_recognises` — criterion 4 — tests the module's the_pair_holds predicate on input the test built; the tests that apply it to the prose layer fail if it is wrong either way
- `test_the_roles_this_module_looks_for_are_the_ones_the_harness_ships` — criterion 4 — tests the module's role_words helper; the role checks that use it fail if it finds none
- `test_the_same_searches_find_the_harness_layer_where_it_is_injected` — criterion 5 — By its docstring its only job is to show that another module's absence check

### tests/test_a_record_commit_that_fails_is_reported.py

- `test_the_hook_refuses_a_commit_and_the_check_sees_a_staged_file` — criterion 4 — tests the module's hook and staging helpers; the refused-record test fails if they are wrong

### tests/test_a_red_suite_is_described_where_it_lands.py

- `test_a_judging_prompt_stating_the_rule_in_one_paragraph_is_not_reported` — criterion 4 — A negative control: it asserts that rule two's helper reports nothing for a built prompt stating the rule in one paragraph
- `test_a_passage_is_a_block_between_blank_lines_with_its_wrapping_collapsed` — criterion 4 — tests the module's paragraphs reader; the paragraph rules and their controls fail if it is wrong
- `test_a_prompt_carrying_no_slot_is_not_reported_as_disagreeing` — criterion 4 — A negative control: it asserts that rule four's helper reports nothing for a built prompt with no slot
- `test_a_prompt_that_declares_no_suite_run_is_outside_the_rule` — criterion 4 — A negative control: it asserts that rule three holds no judging prompt in a built arrangement
- `test_a_prompt_that_judges_nothing_is_outside_the_rule` — criterion 4 — A negative control: it asserts that rule two's helper holds no writing prompt in a built arrangement
- `test_a_stage_that_stops_declaring_the_suite_run_stops_being_held` — criterion 4 — It tests the module's roles() derivation of `authors` on built definitions, with and without the suite-run declaration
- `test_a_workflow_declaring_no_suite_run_puts_its_judge_outside_the_rule` — criterion 4 — It tests the module's roles() derivation on definitions the test built: a judge is held, and is dropped once the suite run is removed
- `test_an_arrangement_that_says_the_right_things_reports_nothing` — criterion 4 — tests the module's arrangement helper; every control built on it asserts an exact problem list
- `test_an_authoring_prompt_making_the_claims_in_one_paragraph_is_not_reported` — criterion 4 — A negative control: it asserts that rule three's helper reports nothing for a built prompt making every claim in one paragraph
- `test_saying_a_red_suite_does_not_hand_the_turn_back_is_not_reported` — criterion 4 — A negative control: it asserts that rule one's helper reports nothing for a prompt the test built that denies the removed behaviour
- `test_the_rule_reads_each_sentence_on_its_own` — criterion 4 — A negative control: it asserts that rule one's helper reports nothing for a built prompt that puts the two halves in separate paragraphs
- `test_the_rules_name_no_prompt_no_stage_and_no_workflow` — criterion 4 — It unparses the module's own rule and reader helpers and asserts their code spells no shipped prompt, stage or workflow name, which checks test helpers' source
- `test_the_shipped_arrangement_is_worth_checking` — criterion 5 — Its docstring calls it "the non-vacuity guard for the shipped assertions below": it shows that tests 490, 496, 502 and 509 have prompts to hold, which is a premise check of other tests

### tests/test_a_red_suite_reaches_the_verifier.py

- `test_no_module_under_orchestration_spells_the_removed_cause` — criterion 1 — story-137 removed the suite-failed self-route cause — with its control `test_the_scan_has_modules_to_scan`
- `test_the_fixture_declares_what_every_case_below_rests_on` — criterion 4 — It checks the module's own built WORKFLOW (one declaring stage, a budget of at least two, three stages, no clean-clone check) and its SUITE_ARTIFACT constant, so that the run cases have something to check

### tests/test_a_refile_over_a_failure_is_reported.py

- `test_every_queue_this_module_drives_is_one_the_test_built` — criterion 4 — tests the refused_entry helper; the tests that use it read the queue beneath the built target and fail otherwise
- `test_no_inspection_in_this_module_runs_without_a_fake_runner` — criterion 5 — It reads its own source and checks its tests — with its control `test_that_scan_reports_a_call_that_would_have_invoked_a_model`
- `test_the_transport_that_plants_a_failed_entry_refuses_rather_than_raises` — criterion 4 — tests fixtures from other test modules; refused_entry asserts the same state itself in every test that calls it

### tests/test_a_removed_test_is_listed_with_the_criterion_it_meets.py

- `test_the_record_the_report_reads_is_the_one_the_validating_stage_writes` — criterion 4 — tests a fixture of another test module; the runs below raise if the premise breaks

### tests/test_a_renamed_kind_keeps_its_filed_briefs.py

- `test_the_two_roots_differ_in_the_record_alone` — criterion 4 — tests the module's two fixtures; each premise is exercised by the tests that use them

### tests/test_a_repair_reaches_outside_the_storys_scope_within_bounds.py

- `test_no_workflow_definition_and_none_of_the_left_alone_paths_changed` — criterion 3 — compares story-183's own two commits, which cannot change — with its control `test_the_same_comparison_tells_an_edited_workflow_apart`

### tests/test_a_routed_finding_is_repaired_unless_the_verdict_says_why.py

- `test_each_permitted_phrase_names_a_different_sentence` — criterion 4 — It holds this module's PERMITTED_DIVERGENCE_PHRASES constant to distinct phrases, each carried by its own sentence of the shipped carrier prompt
- `test_exactly_one_shipped_prompt_may_carry_the_permitted_divergence` — criterion 2 — With the prompts as they stand, the parity walk's per-phrase counts (parity_problems :445-452, run by 522) fail for zero or two permitted prompts, and tests/test_a_verdict_repairs_a_finding_needing_new_validation.py:143 and :149 unpack exactly one
- `test_neither_route_closes_on_nothing_if_it_does_not` — criterion 1 — story-164 removed the closing — with its control `test_the_removed_closing_is_reported_when_it_is_put_back`
- `test_the_default_is_carried_by_more_than_one_shipped_prompt` — criterion 2 — test_the_passages_are_identical_between_the_shipped_prompts asserts `len(texts) > 1` (:531) over the same verifier_prompts() and reads each file, so it fails in every case this one does
- `test_the_field_by_field_comparison_reports_a_field_that_says_something` — criterion 4 — It tests the as_far_as comparison helper on built entries

### tests/test_a_run_estimates_the_whole_story.py

- `test_the_line_no_longer_says_it_excludes_waiting_for_the_machine` — criterion 2 — test_the_line_carries_its_parts_in_the_stated_shape calls the same function with the same inputs and asserts the whole line

### tests/test_a_run_says_which_story_it_is.py

- `test_the_bound_is_a_documented_module_constant_and_the_ellipsis_is_one_character` — criterion 4 — It checks this module's ELLIPSIS constant
- `test_the_titles_this_module_plans_with_are_what_it_expects_printed` — criterion 4 — It checks this module's title constants
- `test_the_two_faulty_artifacts_this_module_writes_are_faulty` — criterion 4 — It checks the UNTITLED and UNPARSEABLE fixtures

### tests/test_a_run_stands_on_its_branch_first.py

- `test_the_history_the_branches_disagree_about_is_what_git_refuses_over` — criterion 4 — Shows with git alone that the escalated_and_fixed fixture yields the divergence git refuses a write-then-checkout over - its docstring: "The fixture's own premise

### tests/test_a_small_finding_is_repaired_or_dropped_never_filed.py

- `test_the_repairable_passage_is_what_it_was_before_this_story` — criterion 3 — compares story-202's own commits — with its control `test_the_unchanged_comparison_reports_a_passage_that_moved`

### tests/test_a_stage_cannot_edit_its_own_story.py

- `test_the_blocked_prefix_is_the_one_the_fixture_rules_declare` — criterion 4 — tests the module's fixture rules and matches_any helper; the escalation counts that use them fail if they are wrong
- `test_the_covered_stages_are_the_workflow_stages_that_declare_a_record` — criterion 4 — It checks this module's RECORDING_STAGES parametrization list

### tests/test_a_stage_declares_how_hard_its_agent_thinks.py

- `test_a_declared_level_is_recorded_where_a_reader_meets_it` — criterion 4 — tests the module's DECLARED fixture with its own readers; the shipped definitions are held by the sweep tests beside it
- `test_the_command_cases_drive_the_runner_itself_and_not_the_stand_in` — criterion 4 — tests the module's own wiring; invoke_run_agent's own check fails both callers if it is wrong
- `test_the_definition_this_repository_configures_is_among_those_swept` — criterion 4 — It checks that this module's shipped_definitions() helper finds the configured workflow
- `test_the_fixture_declares_a_level_on_every_stage_and_on_the_inspection` — criterion 4 — It checks the built DECLARED and UNDECLARED definitions
- `test_the_vocabulary_carries_the_substring_pair_the_reason_reading_survives` — criterion 4 — tests a constant of this module; the test that unpacks it fails if it is missing
- `test_the_vocabulary_has_enough_distinct_levels_to_tell_the_stages_apart` — criterion 4 — It checks that the four levels this module picks from LEVELS are distinct

### tests/test_a_stage_records_every_file_it_touched.py

- `test_the_definitions_this_module_builds_have_something_to_say` — criterion 4 — It checks the built WORKFLOW and GOVERNING definitions
- `test_the_record_names_this_module_declares_are_names_the_harness_lacks` — criterion 4 — It checks that this module's invented record names (test constants) are absent from story_coordinator.py

### tests/test_a_story_is_found_by_its_brief.py

- `test_every_place_puts_the_story_where_the_listing_finds_it` — criterion 4 — A premise check of the module's PLACES builders ("A builder that left its story nowhere would turn every 'not found' below into a fact about the fixture")
- `test_the_unreadable_text_is_one_the_story_reader_cannot_read` — criterion 4 — tests the module's text constants; the unreadable cases fail if they stop being unreadable

### tests/test_a_target_declares_the_kinds_its_briefs_are_filed_under.py

- `test_the_repositorys_list_differs_from_the_harnesss_in_both_directions` — criterion 4 — It checks this module's ADDED, LEFT_OUT and REPOSITORY_KINDS constants

### tests/test_a_targets_configured_values_are_read_not_written.py

- `test_every_board_value_is_bound_by_a_call_to_the_derivation` — criterion 5 — It reads one named test module's source (test_filed_query.py) and checks how that module binds each value — with its control `test_the_same_scan_reports_none_read_when_the_calls_become_literals`
- `test_the_discovery_finds_the_deriving_module_and_the_modules_importing_it` — criterion 4 — It is a premise test whose job is to show the suite-wide scan (250) is over something
- `test_the_invented_board_shares_nothing_with_the_one_this_target_declares` — criterion 4 — It checks that this module's INVENTED values differ from this target's
- `test_the_invented_triage_is_not_the_one_this_target_declares` — criterion 4 — It checks INVENTED_DEFERRING and INVENTED_ROUTING
- `test_the_same_derivation_over_a_copy_reports_what_that_copy_declares` — criterion 4 — It tests the this_targets and sync_constants derivation (helpers in test_filed_query.py) on a copy it builds
- `test_the_scan_leaves_the_parts_of_an_axis_that_are_not_the_boards_alone` — criterion 4 — It checks that the scan helper reports nothing on a built axis whose column is derived

### tests/test_a_test_copying_a_declared_value_fails_verification.py

- `test_the_prompts_read_here_are_the_shipped_verifier_prompts` — criterion 4 — It checks that two test helpers find the same prompts: shipped_judging, and verifier_prompts from test_a_routed_finding_is_repaired_unless_the_verdict_says_why.py

### tests/test_a_verdict_asks_for_the_assertion_its_repair_needs.py

- `test_every_rule_the_repairable_paragraph_already_stated_is_still_stated` — criterion 3 — compares story-215's own commits — with its control `test_the_comparison_reports_a_rule_that_stopped_being_stated`
- `test_the_borrowed_periphrases_are_the_prompts_own_vocabulary` — criterion 4 — It holds this module's BORROWED exemption list, which routes_named_in sets aside, to phrases the shipped prompt uses outside the instruction
- `test_the_built_workflow_is_the_arrangement_these_claims_need` — criterion 4 — It checks this module's WORKFLOW and its two findings
- `test_the_definition_declaring_that_stage_is_the_one_whose_prompt_carries_it` — criterion 4 — It checks that two of this module's helper derivations name the same workflow
- `test_the_two_prompts_are_told_apart_by_a_declaration_and_not_by_a_name` — criterion 2 — tests/test_a_verdict_repairs_a_finding_needing_new_validation.py has a test of the same name making the same assertions and more

### tests/test_a_worktree_carries_its_build_state.py

- `test_a_fresh_worktree_does_not_have_the_interpreters_at_all` — criterion 4 — It checks the invoked_tree and fresh_worktree fixtures: the interpreters are installed in the invoked tree and absent from a worktree cut from it
- `test_the_mutant_differs_from_todays_coordinator_in_that_one_call` — criterion 4 — tests the module's mutant fixture; test_reverting_the_linking_leaves_the_run_unable_to_run_the_suite fails if the mutant still links
- `test_the_run_works_in_a_worktree_that_is_not_the_invoked_tree` — criterion 5 — Its docstring calls it "the premise the whole section rests on": it shows that the section's run cases look at a worktree rather than at the invoked tree, where the interpreter was never missing

### tests/test_a_worktree_is_named_for_its_story.py

- `test_the_scan_reads_the_directory_it_is_given` — criterion 4 — tests the module's own scan helpers on empty input

### tests/test_an_empty_answer_asks_the_approval_again.py

- `test_the_answers_this_module_uses_are_what_they_claim_to_be` — criterion 4 — tests the module's answer constants; the approval tests that use them fail if one is wrong

### tests/test_an_unapproved_plan_is_approved_when_its_story_is_run.py

- `test_the_screened_artifact_carries_more_opening_than_is_shown` — criterion 4 — It checks the screened() test helper and UNSHOWN
- `test_the_stage_that_stops_each_run_is_one_no_shipped_workflow_defines` — criterion 4 — tests the module's UNDEFINED_STAGE constant; the runs that expect it in stderr fail if a workflow defined it

### tests/test_archived_check_results.py

- `test_every_declared_check_name_is_one_the_harness_does_not_carry` — criterion 4 — It checks that the fixture's invented result names are absent from story_coordinator.py
- `test_the_fixture_declares_a_check_on_every_stage_that_runs_one` — criterion 4 — It checks that this module's WORKFLOW puts each check on the expected stage

### tests/test_artifact_schemas.py

- `test_the_three_rewritten_prompts_contain_no_inline_json_body` — criterion 1 — story-004 replaced the inline JSON bodies with schema placeholders; none came back

### tests/test_attempt_archiving.py

- `test_context_assembler_is_unchanged` — criterion 4 — Restated over constructed stories: it tests _unchanged_by_this_story / conftest.constructed_story_diff on built histories, so the helper is its only subject
- `test_the_definitions_this_story_reads_are_unchanged` — criterion 4 — As line 539 over four directories

### tests/test_baseline_honesty.py

- `test_a_module_that_builds_its_own_repository_is_unflagged` — criterion 2 — It reads five named non-exempt modules and asserts no flags; the scan BH:365 runs the same check over every scanned module and fails in every such case
- `test_a_repaired_assertion_fails_when_its_subject_is_violated` — criterion 4 — tests the module's repaired-assertion helper on a story the test builds
- `test_a_repaired_assertion_passes_when_its_subject_is_respected` — criterion 4 — tests the module's repaired-assertion helper on a story the test builds
- `test_an_uncommitted_validation_file_falls_back_to_the_working_tree` — criterion 4 — tests conftest.story_commit_range on a history the test builds
- `test_each_direction_of_the_agreement_fails_when_it_should` — criterion 4 — It tests the disagreements() helper on sets the test builds; the scan :3901 asserts reported == listed itself (BH:3924), so a broken helper only blurs its message
- `test_each_new_rule_states_what_it_does_not_cover` — criterion 5 — It reads this module's own "What it does not cover" comment blocks for four scans
- `test_every_declared_reader_states_why_the_shipped_artifact_is_its_subject` — criterion 4 — It checks DECLARED_LIVE_ARTIFACT_READERS's reasons are non-empty and eight words long, a test constant
- `test_every_entry_is_classified_and_every_subject_states_its_reason` — criterion 4 — It checks DECLARED_HISTORY_READERS's classification and reason lengths, a test constant; the equality scan :3901 still reddens on any undeclared reader
- `test_exactly_one_module_is_exempt_and_it_holds_the_shared_resolution` — criterion 4 — It pins EXEMPT_MODULES to a literal and reads conftest.py; a widened exemption is an edit to a test the verifier already reads
- `test_exactly_one_module_may_build_one_and_it_holds_the_shared_loaders` — criterion 4 — It pins CONSTRUCTION_EXEMPT_MODULES, reads conftest.py and checks the constructing_modules partition
- `test_exactly_one_module_may_read_one_and_it_holds_the_shared_reader` — criterion 4 — It pins READER_EXEMPT_MODULES, reads conftest.py and checks the reading_modules partition
- `test_the_ceiling_rejects_a_pending_list_one_entry_longer` — criterion 4 — It tests within_the_ceiling on a list the test builds
- `test_the_ceilings_own_evaluation_reads_nothing_out_of_this_history` — criterion 5 — It reads this module's own source (the ceiling predicate and two tests) through its scans and checks PENDING_CEILING is a literal int
- `test_the_construction_scan_leaves_these_alone` — criterion 4 — Negative-only: composed benign sources fed to module_construction
- `test_the_control_removes_the_commit_graph_guidance_and_nothing_else` — criterion 4 — It tests the helper without_the_commit_graph_guidance's cut on the rendering
- `test_the_declared_history_list_is_a_list_and_not_a_derivation` — criterion 5 — A separate premise check reading this module's AST so the history equality cannot hold by construction
- `test_the_declared_list_is_a_list_and_not_a_derivation` — criterion 5 — A separate premise check reading this module's AST so the live-artifact equality cannot hold by construction
- `test_the_glob_this_rule_runs_over_found_modules` — criterion 4 — A separate premise check that all_modules() finds modules
- `test_the_history_scan_leaves_these_alone` — criterion 4 — Negative-only: composed benign sources fed to history_reads
- `test_the_live_artifact_rules_stated_limits_are_in_the_module_and_are_true` — criterion 5 — It reads this module's own limits prose, plus benign probes of the helper
- `test_the_live_artifact_scan_leaves_these_alone` — criterion 4 — Negative-only: composed benign sources fed to live_artifact_reads
- `test_the_mutation_scan_leaves_these_alone` — criterion 4 — Negative-only: composed benign sources fed to mutation_controls
- `test_the_narrowed_assertions_still_catch_an_edited_story_artifact` — criterion 4 — tests conftest.story_diff with its MD filter on a history the test builds
- `test_the_narrowing_is_exactly_the_storys_own_new_artifact` — criterion 3 — It reads story-007's own merged commit range to check test_stage_output_ownership's MD narrowing lets through exactly story-007.yaml (also 5: it holds another test's narrowing)
- `test_the_pending_list_is_within_the_declared_ceiling` — criterion 4 — It compares the registry's pending count with PENDING_CEILING, two constants of this module
- `test_the_planted_assertion_scan_leaves_these_alone` — criterion 4 — Negative-only: composed benign sources fed to planted_assertions
- `test_the_read_story_051_spent_its_retry_budget_on_is_listed_as_pending` — criterion 5 — It checks one named test module (test_documented_claim_support.py) is neither reported nor listed
- `test_the_reader_scan_leaves_these_alone` — criterion 4 — Negative-only: composed benign sources fed to git_text_reads
- `test_the_recovered_baseline_sources_are_the_baseline_sources` — criterion 4 — as above
- `test_the_recovered_text_really_is_the_pre_repair_text` — criterion 4 — tests a helper of this module; the planted control that uses it fails if it is wrong
- `test_the_repaired_files_no_longer_carry_what_they_carried_before` — criterion 2 — test_no_module_in_the_suite_resolves_a_dishonest_baseline runs the same scan over every module
- `test_the_resolution_raises_when_the_history_does_not_reach_far_enough` — criterion 4 — tests conftest.story_commit_range's refusal on a history the test builds
- `test_the_resolution_raises_when_the_run_commit_has_no_parent` — criterion 4 — tests conftest.story_commit_range's refusal on a history the test builds
- `test_the_resolution_returns_the_run_commit_and_its_parent` — criterion 4 — tests conftest.story_commit_range on a history the test builds
- `test_the_run_commit_is_not_an_earlier_commit_on_the_same_story` — criterion 4 — tests conftest.story_commit_range on a history the test builds
- `test_the_same_file_in_the_working_tree_is_reported_by_nothing` — criterion 2 — It checks named module test_git_history_loading_retired.py under four rules; the scans BH:365, :615, :860 and :1225 each cover that module and fail in every such case
- `test_the_same_violation_goes_green_under_the_baseline_this_story_removed` — criterion 4 — tests conftest.story_diff and git on a history the test builds
- `test_the_scan_discovers_modules_and_finds_some` — criterion 4 — A separate premise check that scanned_modules() finds modules
- `test_the_scan_leaves_the_two_modules_named_for_a_story_subject_alone` — criterion 2 — Its over-match half checks two named real files; the scan :1902 globs tests/ and fails in every such case; its regex match is the control of that half and goes with it (:1913 plants story-numbered names for the scan)
- `test_the_sound_control_of_the_same_shape_is_left_alone` — criterion 5 — It reads test_mutation_controls.py and asserts it is unflagged (C2 with the scan :4627), with a plant built from that module's text backing that named check
- `test_the_three_rules_are_stated_separately_and_none_derives_another` — criterion 5 — It reads this module's own scan bodies, vocabularies and prose
- `test_this_rule_draws_nothing_from_the_five_above` — criterion 5 — It reads this module's own call graph, vocabularies and prose
- `test_this_rule_draws_nothing_from_the_seven_above` — criterion 5 — It reads this module's own call graph and vocabularies
- `test_this_rule_draws_nothing_from_the_six_above` — criterion 5 — It reads this module's own call graph and vocabularies
- `test_this_rule_names_no_exempt_module_and_says_why` — criterion 5 — It reads this module's own source: the *_EXEMPT_MODULES names, the body of the scan at :1225 and the rule's prose
- `test_this_rule_states_what_it_does_not_cover` — criterion 5 — It reads this module's own limits prose

### tests/test_baseline_resolution_is_single.py

- `test_no_module_under_tests_defines_the_folded_helper` — criterion 1 — story-026 folded story_revision into conftest; the standing rule is test_only_conftest_resolves_a_storys_own_commit_range, which stays
- `test_no_test_was_weakened_skipped_or_deleted` — criterion 3 — reads story-026's own commits
- `test_only_the_caller_changed_and_only_the_helper_was_removed` — criterion 3 — as above
- `test_story_011_is_still_unflagged_by_the_baseline_check` — criterion 3 — reads frozen input
- `test_story_011_now_imports_the_shared_resolution` — criterion 3 — as above
- `test_story_016_kept_everything_else_it_asserts` — criterion 4 — reads frozen texts and constants of another test module
- `test_the_differential_module_loading_is_untouched` — criterion 3 — as above
- `test_the_docstring_names_the_shared_resolution_not_the_deleted_one` — criterion 3 — as above
- `test_the_intact_list_lost_exactly_one_entry_and_kept_seven` — criterion 3 — reads story-026's own commits
- `test_the_intact_list_passes_against_the_file_it_actually_reads` — criterion 4 — as above
- `test_the_named_survivors_are_unchanged` — criterion 3 — as above
- `test_the_pair_that_assertion_names_is_the_pair_it_named_before` — criterion 3 — as above
- `test_the_positive_guard_on_a_head_resolved_source_survives` — criterion 3 — as above
- `test_the_recovered_pre_story_sources_are_the_pre_story_sources` — criterion 3 — reads story-026's own commits
- `test_the_removal_is_recorded_beside_the_list` — criterion 3 — as above
- `test_the_repointed_comparison_is_bounded_at_this_storys_endpoint` — criterion 3 — as above
- `test_the_repointed_comparison_still_fails_when_its_subject_is_violated` — criterion 4 — runs a removed frozen test under a monkeypatch; goes with it
- `test_the_rewritten_assertion_fails_when_its_story_violates_its_subject` — criterion 4 — as above
- `test_the_rewritten_assertion_guards_the_paths_it_guarded_before` — criterion 3 — as above
- `test_the_rewritten_assertion_passes_when_its_story_respects_its_subject` — criterion 4 — tests a helper in tests/test_execution_history.py on a history the test builds
- `test_the_same_violation_is_invisible_to_a_head_baseline` — criterion 4 — tests conftest.story_diff on a history the test builds
- `test_the_shared_resolution_kept_its_signature` — criterion 4 — tests conftest helpers' signatures; every caller fails on a breaking change
- `test_the_shared_resolution_names_the_pair_the_deleted_mechanism_named` — criterion 3 — resolves story-011's own merged commits, whose answer cannot change
- `test_the_surviving_intact_list_still_fails_when_its_subject_is_violated` — criterion 4 — runs a removed frozen test under a monkeypatch; goes with it
- `test_this_story_left_it_alone` — criterion 3 — compares story-026's own commits — with its control `test_the_scope_assertion_above_can_fail`

### tests/test_bookkeeping_self_route_budget.py

- `test_every_bookkeeping_cause_is_driven_to_a_failure` — criterion 4 — It checks that this module's SEQUENCES parametrization list covers the shipped bookkeeping subset
- `test_the_two_definitions_differ_by_exactly_the_bookkeeping_budget` — criterion 4 — It checks the built SPLIT and UNSPLIT definitions

### tests/test_branch_base.py

- `test_story_branch_no_longer_promises_no_default_base_branch` — criterion 1 — story-030 retired the promise
- `test_the_prefix_half_of_the_promise_still_holds` — criterion 2 — test_orchestration_holds_exactly_one_literal_branch_name fails for any literal in story_branch

### tests/test_brief_fetch.py

- `test_the_built_root_holds_what_this_module_says_it_holds` — criterion 4 — tests the module's harness fixture; the fetch and refusal cases fail if it is wrong

### tests/test_clean_clone_check.py

- `test_no_file_under_github_is_changed_by_story_033` — criterion 4 — restated over a story the test builds — with its control `test_the_same_comparison_reports_the_file_story_033_did_change`
- `test_the_commits_describing_the_cause_as_unestablished_still_say_so` — criterion 3 — reads only past commit messages — with its control `test_the_same_search_finds_nothing_when_the_phrase_is_not_there`
- `test_the_new_schema_ships_and_both_inventories_still_assert_equality` — criterion 5 — Its loop reads the source of tests/test_schema_validator.py and tests/test_artifact_schemas.py and checks they still assert equality (shipped_schemas() present, no issubset, no >= after SHIPPED), i.e. what other tests assert
- `test_the_placeholder_renders_when_the_check_has_not_run` — criterion 2 — test_every_prompt_still_renders_with_no_leftover_placeholder asserts the same of every prompt
- `test_the_previous_command_clones_the_same_repository_without_that_entry` — criterion 4 — Its docstring says it shows "the mutant module is not simply broken"
- `test_the_reconstructed_bug_passes_in_the_working_tree` — criterion 4 — runs only a fixture command; test_a_clone_without_the_story_committed_is_caught fails if the premise breaks
- `test_the_snapshot_this_replaced_reports_a_foreign_directory` — criterion 2 — test_the_narrowed_assertion_ignores_a_scratch_directory_it_did_not_make makes the same call and asserts more
- `test_the_three_named_ci_tests_are_not_modified_by_story_033` — criterion 4 — as above

### tests/test_command_transport.py

- `test_the_bounds_the_process_group_tests_rest_on_are_ordered` — criterion 4 — It asserts the ordering of this module's own timing constants
- `test_the_fixture_check_reports_a_command_this_module_did_not_write` — criterion 4 — It tests the fixture_command_problems helper by pointing it at scripts/l5-sync
- `test_the_pid_reader_answers_none_for_a_path_the_redirect_has_only_opened` — criterion 4 — tests the module's recorded_pid helper; the load guard drives all three states through it
- `test_this_story_left_the_queue_and_the_coordinator_alone` — criterion 4 — restated over a story the test builds

### tests/test_completion_survives_merge.py

- `test_the_story_range_endpoint_resolves_to_the_amended_escalation_tip` — criterion 4 — It tests the conftest range helper (story_commit_range through constructed_story_range) on the amended escalation shape

### tests/test_config_keys_are_obeyed.py

- `test_every_declared_key_has_a_proof_and_every_proof_names_a_declared_key` — criterion 5 — It checks that this module's KEY_PROOFS mapping names a proof for every key the schema declares, which is a check of what a test mapping names — with its controls `test_the_coverage_comparison_reports_a_declared_key_with_no_proof`, `test_the_coverage_comparison_reports_a_proof_naming_an_undeclared_key`
- `test_every_proof_names_a_function_this_module_actually_defines` — criterion 5 — It reads this module's own source to check that every test KEY_PROOFS names exists, so it checks what a test mapping names
- `test_every_token_exempt_key_states_why_and_carries_a_value_of_its_own` — criterion 4 — It holds this module's own fixture numbers to orderings among themselves and against the harness defaults: the exempt VARYING values, the sleeps, seeded counts, written findings and inspected files
- `test_every_varying_value_carries_the_distinctive_token` — criterion 4 — It checks that this module's VARYING test data carries TOKEN
- `test_no_proof_value_is_a_default_or_this_repositorys_own_configured_value` — criterion 4 — It compares this module's VARYING with FALLBACKS (a table typed into the test) and with this repository's config, and checks that the three key sets agree — with its controls `test_the_decay_check_reports_a_proof_value_changed_to_its_fallback`, `test_the_decay_check_reports_a_proof_value_set_to_this_repositorys_own`
- `test_the_inventory_agrees_in_both_directions_with_the_new_schema_present` — criterion 2 — It runs test_schema_validator.py::test_shipped_schemas_are_exactly_the_named_ones and test_artifact_schemas.py::test_schemas_directory_holds_exactly_the_named_schemas in a copy and asserts they pass
- `test_the_pristine_copy_runs_every_proof_green` — criterion 5 — It runs every KEY_PROOFS test in a copy and asserts they pass
- `test_the_runner_arguments_and_the_terminal_mode_are_the_only_argument_list_proofs` — criterion 4 — It checks the `kind` labels in this module's KEY_PROOFS constant, and no test reads those labels
- `test_the_scan_does_not_count_a_subscript_through_a_variable` — criterion 4 — It checks the key-read helper's answer on a built module (no false positive)
- `test_the_scan_reads_the_scripts_that_carry_no_py_suffix` — criterion 4 — It checks that this module's sources_to_scan helper lists l5-plan, and pins the one key l5-plan reads
- `test_this_story_left_the_harnesss_own_behaviour_alone` — criterion 4 — restated over a story the test builds — with its control `test_the_unchanged_comparison_can_tell_a_changed_path_apart`

### tests/test_configured_test_location.py

- `test_the_tester_prompt_names_no_directory_and_no_framework_filename` — criterion 2 — test_no_prompt_in_the_repository_names_either runs the same check over every prompt

### tests/test_contract_assertions_bite.py

- `test_a_head_baseline_would_make_the_diff_assertions_vacuous` — criterion 4 — as above
- `test_every_name_a_narrowed_run_selects_is_a_test_the_contract_file_defines` — criterion 5 — It parses tests/test_coordinator_contract.py and holds the -k names this module's nested runs pass to that file's own top-level definitions, so it checks what another test module defines — with its control `test_the_helpers_that_served_only_them_are_gone`
- `test_every_surviving_assertion_in_story_011_is_unchanged` — criterion 3 — compares two frozen story-016 copies
- `test_files_under_tests_parse` — criterion 5 — It reads every tests/test_*.py and asserts each one parses, to guard this module's AST reads of test files
- `test_the_baseline_is_not_this_storys_own_file` — criterion 3 — reads a frozen story-016 copy; the inequality could fail only if a file were restored to its pre-story-016 text
- `test_the_baseline_resolution_refuses_rather_than_comparing_nothing` — criterion 4 — as above; tests/test_validation_module_naming.py::test_the_guard_did_not_turn_the_refusal_into_a_pass holds the refusal on a longer history
- `test_the_baseline_resolution_the_prompt_scope_assertion_needs_is_intact` — criterion 3 — reads only a frozen story-016 copy; its two callers in tests/test_baseline_resolution_is_single.py go too
- `test_the_baseline_walks_past_every_later_commit_not_just_one` — criterion 4 — as above
- `test_the_baseline_walks_past_this_storys_own_commit` — criterion 4 — tests the resolved_baseline_in helper on histories the test builds; since story-053 nothing reads shipped history through it
- `test_the_contract_file_exists_and_is_not_named_for_a_story` — criterion 5 — It checks another test module's file name
- `test_the_contract_file_passes_against_an_unmutated_coordinator` — criterion 5 — It runs the contract tests in an unmutated copy to show that 250's red runs come from the mutation and not from the copy, which makes it a premise check of another test
- `test_the_contract_holds_when_a_run_gains_an_artifact_and_an_event` — criterion 5 — It runs the contract tests against a coordinator mutated to write a permitted extra artifact and event, and asserts they still pass
- `test_the_functions_that_did_change_are_only_those_that_took_the_baseline` — criterion 3 — compares two frozen story-016 copies; its caller in tests/test_baseline_resolution_is_single.py goes too
- `test_the_helpers_that_served_only_them_are_gone` — criterion 1 — story-016 removed the five helpers
- `test_the_named_survivors_are_present_and_unchanged` — criterion 3 — compares two frozen story-016 copies
- `test_the_run_directory_contract_is_a_subset_check_not_an_equality` — criterion 5 — It reads the contract file's source for the text "required_artifacts() <= present", which is what another test asserts
- `test_the_six_comparison_tests_are_gone` — criterion 1 — story-016 removed the six comparison tests
- `test_the_state_field_set_is_read_from_the_dataclass_not_typed_out` — criterion 5 — It parses tests/test_coordinator_contract.py to check that the file calls dataclasses.fields(RunState), which is a check on how another test is written
- `test_the_surviving_prompt_scope_assertion_still_passes` — criterion 5 — runs tests/test_execution_history.py::test_no_prompt_template_was_changed_by_this_story, which also goes

### tests/test_contract_run_is_built_once.py (deleted whole: every test in it goes)

- `test_a_mutated_copy_leaves_the_shared_run_and_a_later_copy_unchanged` — criterion 4 — tests fixture isolation; a leak fails later readers
- `test_a_mutated_harness_copy_leaves_the_template_and_a_later_copy_unchanged` — criterion 4 — tests fixture isolation; a leak fails the pristine-copy proof
- `test_a_selection_matching_nothing_passes_nothing_and_exits_non_zero` — criterion 5 — It drives pytest through the bite module's helpers with a -k that matches nothing, to show what the narrowed runs' "something passed" assertion can detect
- `test_each_shape_returns_a_copy_under_tmp_path_holding_the_shared_runs_files` — criterion 4 — tests the copy fixtures; the contract tests fail on a wrong copy
- `test_no_module_this_story_changed_reads_a_clock` — criterion 4 — checks three test modules for clocks; the load guard's suite-wide scan fails if one starts reading a clock unclassified
- `test_the_artifact_and_event_case_selects_the_run_directory_events_and_state_tests` — criterion 4 — checks constants of another test module
- `test_the_completion_target_is_the_repository_the_shared_run_committed_into` — criterion 4 — tests fixture identity
- `test_the_contract_file_alone_drives_the_coordinator_once_per_shape` — criterion 4 — tests the contract module's fixtures; a regression only slows the suite — with its control `test_every_shape_is_read_by_more_than_one_test_so_the_count_is_a_saving`
- `test_the_control_selects_the_union_of_the_violations_names` — criterion 4 — compares two constants of another test module
- `test_the_copied_trees_are_real_directories_not_links_back_to_this_repository` — criterion 4 — It tests the harness_copy fixture of tests/test_config_keys_are_obeyed.py: that its trees and test files are real paths under the copy
- `test_the_functions_this_story_touched_in_the_config_keys_module_read_no_clock` — criterion 4 — checks test code for clocks; a sleep there only slows it
- `test_the_harness_copy_is_a_per_test_copy_of_a_session_template` — criterion 4 — tests a fixture; the config-key proofs fail on a wrong copy
- `test_the_mutation_cases_and_the_pristine_control_take_the_copy_fixture` — criterion 5 — It parses tests/test_config_keys_are_obeyed.py and checks that two named tests list harness_copy among their arguments, i.e. what other tests take
- `test_the_nested_run_passes_a_selection_and_requires_it_to_select_something` — criterion 4 — reads another test module's source; a run selecting nothing already fails
- `test_the_per_test_path_drives_no_run` — criterion 4 — tests fixture speed
- `test_the_shapes_are_the_ones_the_contract_module_hands_out` — criterion 4 — tests the fixtures; a shape with no fixture fails through getfixturevalue
- `test_the_shared_run_is_module_scoped_and_the_copy_is_function_scoped` — criterion 4 — tests fixture scopes
- `test_two_copies_of_one_shape_in_one_test_are_two_directories` — criterion 4 — tests the copy fixture

### tests/test_coordinator_contract.py

- `test_a_completed_runs_commit_holds_the_message_the_contract_names` — criterion 2 — test_the_composed_message_and_the_committed_one_are_the_same_message fails in every case this does
- `test_a_run_gaining_an_artifact_and_an_event_still_satisfies_every_contract` — criterion 4 — It asserts that the module's three contract helpers still accept a real run copy after the test adds an extra artifact and an extra note event
- `test_the_marker_the_contract_checks_is_the_constant_the_coordinator_writes` — criterion 2 — test_the_composed_message_and_the_committed_one_are_the_same_message (979) runs completion_commit_problems over the output of story_coordinator.completion_commit_message
- `test_the_required_artifacts_are_derived_from_the_workflow_definition` — criterion 4 — It checks that the module's required_artifacts() helper includes every stage output of the module's own built WORKFLOW, which is a helper tested on test-built input
- `test_the_run_directory_assertion_permits_an_artifact_it_does_not_name` — criterion 2 — test_a_completed_run_produces_the_artifacts_it_must fails in every case this does on the same shared run

### tests/test_coordinator_runs_the_suite.py

- `test_the_declared_artifact_name_is_one_the_harness_does_not_carry` — criterion 4 — It checks that the test constant SUITE_ARTIFACT is absent from the coordinator's source and present in the module's built WORKFLOW
- `test_the_derived_collection_names_the_three_shipped_records` — criterion 4 — It checks the module's derived constant COORDINATOR_RECORD_SCHEMAS (three distinct shipped stems, one per declaration key) so that 1247's parametrization is not emptied — with its control `test_the_resolution_reports_an_artifact_no_shipped_schema_describes`
- `test_the_fixture_declares_the_check_on_one_stage_with_room_to_self_route` — criterion 4 — It checks the module's own built WORKFLOW constant (one declaring stage, its declaration, a budget of at least two) so that the run cases have something to check
- `test_the_fixture_really_makes_three_distinct_suite_runs` — criterion 4 — Its docstring calls it "the premise the parametrization rests on": it checks the all_three_run fixture and the THREE_ARTIFACTS constant (three distinct names and three suite-rerun-started events)
- `test_the_scan_has_modules_to_scan` — criterion 5 — It holds another test's parametrization: 1384's ORCHESTRATION_MODULES must be non-empty and include story_coordinator.py
- `test_the_shipped_tester_prompt_carries_no_instruction_to_run_the_suite` — criterion 1 — story-066 removed the tester's instruction to run the suite; the Bash guard now refuses a run — with its control `test_that_scan_reports_the_instruction_that_was_removed`

### tests/test_correction_pass.py

- `test_declared_categories_route_somewhere_other_than_the_declared_entry` — criterion 4 — It asserts properties of the module's WORKFLOW literal (two or more categories route away from the declared entry; FINDING_FOR covers ROUTES), nothing shipped
- `test_the_declared_entry_is_a_stage_the_fixture_defines` — criterion 4 — It asserts the module's literal correction_pass declaration names a defined stage other than the verifier — a property of a constant under tests/
- `test_the_undeclared_category_really_is_undeclared` — criterion 4 — tests the module's own workflow literal; the escalation cases fail if the category were declared

### tests/test_cross_run_history.py

- `test_the_blocked_prefix_is_the_one_the_fixture_rules_declare` — criterion 4 — tests the module's fixture rules; the escalation cases fail if they are wrong

### tests/test_defective_retry_guidance.py

- `test_the_workflow_these_runs_are_driven_against_still_has_a_subject` — criterion 4 — It asserts that the module's own probe `fixture` gives the verifier a self-route budget, a conditional artifact and a ceiling of two or more — properties of a fixture under tests/

### tests/test_documented_claim_support.py

- `test_the_reverted_control_is_wired_to_the_decision_it_claims_to_revert` — criterion 4 — It tests the module's helper revert_the_quantity_test — that its monkeypatch changes what claim_support_check reports — on the very sentence test_a_spelled_out_quantity_is_reported already drives
- `test_the_schema_uses_only_keywords_the_shipped_validator_supports` — criterion 2 — tests/test_artifact_schemas.py::test_no_schema_constrains_a_field_the_validator_cannot_check makes the same check over every manifest schema
- `test_this_module_holds_exactly_one_test_of_the_report_a_claim_behaviour` — criterion 5 — It reads this module's own source (`MODULE_SOURCE = Path(__file__).read_text(...)`, :1904) to count the tests that drive ADDED_CLAIM, and checks the constant ADDED_CLAIM is multi-clause prose

### tests/test_documenter_before_verification.py

- `test_the_move_changed_no_stage_declaration` — criterion 3 — compares only frozen story-045 copies of the workflow

### tests/test_documenter_is_governed.py

- `test_no_confined_stages_template_still_says_a_needed_edit_stands` — criterion 1 — story-184 removed the three phrases
- `test_the_shipped_story_workflow_confines_the_documenter_and_another_stage` — criterion 2 — test_the_confinement_paragraph_is_identical_in_every_confined_stages_template asserts `len(paragraphs) >= 2` over distinct prompts (:1199), and 480 asserts the documenter is confined in both workflows
- `test_the_target_suite_is_green_as_built_and_red_without_the_helper` — criterion 4 — It runs the built target's suite in three states, so it tests fixture data

### tests/test_escalation_resume.py

- `test_the_completion_commit_is_byte_for_byte_the_code_it_was` — criterion 3 — compares only frozen story-020 copies
- `test_the_escalation_summary_is_the_text_it_was` — criterion 3 — compares only frozen story-020 copies
- `test_this_story_edited_no_blocked_path_and_added_no_artifact` — criterion 4 — restated over a story the test builds

### tests/test_escalation_summary.py

- `test_this_story_added_no_schema` — criterion 4 — restated over a story the test builds; exercises only conftest's story helpers

### tests/test_every_planning_outcome_that_leaves_a_plan_names_the_run_that_offers_it.py

- `test_no_source_tells_the_developer_to_plan_from_a_terminal` — criterion 1 — story-231 retired the instruction — with its control `test_the_retired_instruction_scan_reports_one_planted`

### tests/test_every_story_and_brief_opens_in_plain_english.py

- `test_the_inspectors_prompt_was_left_alone` — criterion 3 — compares story-180's own commits — with its control `test_the_same_diff_reports_a_path_this_story_did_change`
- `test_the_not_in_scope_description_no_longer_makes_the_claims_found_untrue` — criterion 1 — story-239 removed the two claims; the new statements are held by test_the_not_in_scope_description_says_what_an_entry_is_and_what_reads_it

### tests/test_execution_history.py

- `test_no_prompt_template_was_changed_by_this_story` — criterion 4 — restated over a story the test builds; exercises only conftest's story helpers

### tests/test_filed_query.py

- `test_every_axis_the_classification_is_written_over_carries_values` — criterion 4 — Its stated job is to show that the sweep over CLASSIFICATION (3459) has values to drive
- `test_the_bounds_the_process_group_tests_rest_on_are_ordered` — criterion 4 — It orders this module's own timing constants
- `test_the_fixture_check_reports_a_command_this_module_did_not_write` — criterion 4 — It tests the fixture_command_problems test helper on a shipped path
- `test_the_routing_cases_are_drawn_from_what_the_installed_copy_declares` — criterion 4 — Its stated job is the premise of the ROUTED drives (4125, 4153)
- `test_the_stub_fixture_and_the_in_process_drives_set_the_same_names` — criterion 4 — tests the stub_tracker fixture; a divergence only makes drives slower
- `test_the_template_declares_the_constants_the_board_tests_override` — criterion 4 — Its stated job is what board_environment_for rests on: the template declares the constants that helper overrides, with the prefix the stub strips, and the call lists the board sweep parametrizes over are non-empty
- `test_this_repository_holds_none_of_the_three_old_directories` — criterion 1 — story-130 deleted the six per-job scripts; the guard holds that removed text gone
- `test_this_story_left_the_filing_path_alone` — criterion 4 — restated over a story the test builds

### tests/test_forced_adaptation_declaration.py

- `test_the_corrected_prose_no_longer_states_the_removed_absolute` — criterion 1 — story-068 removed the absolute
- `test_the_fixture_workflow_is_one_this_repository_does_not_ship` — criterion 4 — It asserts properties of the module's fixture-workflow constants and its roots() helper (non-empty derivation, no stage or prefix shared with the shipped workflow, files where roots() puts them) — test constants and a helper
- `test_the_planner_prompt_no_longer_says_a_grant_is_needed_either_way` — criterion 1 — story-068 removed the clause; the replacement is held by test_the_planner_prompt_distinguishes_the_declaration_from_the_grant
- `test_the_two_reconstructions_below_are_of_the_artifacts_they_claim` — criterion 4 — It tests the module's reconstruction helpers (committed, without_grants, declaring_entry): that they parse, lose exactly the grants and gain the declaration

### tests/test_foreign_work_refusal.py

- `test_neither_terminal_commit_was_changed_to_achieve_any_of_this` — criterion 3 — compares only frozen story-021 copies
- `test_story_013s_archived_commit_is_the_regression_this_closes` — criterion 3 — reads only archived story-013 files, unchanged since 2026-08-12
- `test_the_frozen_evidence_says_what_the_archive_says` — criterion 3 — reads only archived files

### tests/test_git_history_loading_retired.py

- `test_a_clone_that_cannot_be_made_raises_with_what_git_said` — criterion 4 — tests the diagnostic wording of a test helper
- `test_a_copy_of_a_main_checkout_carries_what_it_carried_before` — criterion 4 — As line 1255, from a main checkout
- `test_a_copy_of_a_worktree_has_a_git_directory_of_its_own` — criterion 4 — It tests this module's copy_repository helper on a built worktree
- `test_a_directory_newly_ignored_is_excluded_with_no_edit_to_this_module` — criterion 4 — tests copy_repository; a break only makes it slower
- `test_a_freshly_made_copy_holds_no_path_the_repository_ignores` — criterion 4 — tests this module's copy_repository helper; a break only makes it slower
- `test_an_assertion_reads_that_evidence` — criterion 5 — It reads the bodies of test_foreign_work_refusal.py::test_a_story_artifact_no_longer_reaches_a_story_commit and test_rerun_refusal.py's reader for "evidence"/"demonstrated" and assert counts
- `test_each_deleted_baseline_failure_has_its_subject_accounted_for` — criterion 1 — It guards that two tests story-029 deleted stay deleted, reading frozen baseline text and the archive
- `test_each_deleted_reproduction_left_a_record_a_reader_can_find` — criterion 3 — It reads only the frozen archive records under .harness/runs-archive/ and story-029's baseline text (plus that two names a past story deleted stay gone, 1)
- `test_each_folded_caller_carried_its_own_copy_at_the_baseline` — criterion 1 — The control of line 772 over story-029's frozen baseline text; it goes with its check (line 194 keeps regression evidence for the construction scan)
- `test_each_restated_assertion_exists_and_names_its_subject` — criterion 5 — It reads the bodies of the eleven tests RESTATED names in four other test modules
- `test_each_scan_matches_on_constructs_and_names_no_helper` — criterion 5 — It reads test_baseline_honesty.py's two scan bodies for helper names
- `test_each_scan_states_the_limits_it_does_not_cover` — criterion 5 — reads the limits prose of tests/test_baseline_honesty.py's scans
- `test_each_test_failing_at_the_baseline_now_exists_and_is_not_skipped` — criterion 5 — It reads four named tests' bodies and checks they appear in RESTATED
- `test_each_text_only_assertion_constructs_no_module` — criterion 5 — It reads the same six named tests' bodies for module construction
- `test_each_text_only_assertion_kept_its_subject_strictness_and_control` — criterion 5 — It compares the comparison operators and subjects of six named tests at story-029's two bounds
- `test_neither_record_claims_to_have_been_produced_by_rerunning_the_code` — criterion 3 — It reads only the two frozen evidence.json records (the SCAN-HIT was noise: it never reads test_baseline_honesty.py)
- `test_no_deleted_recovery_helper_name_appears_in_the_scans_module` — criterion 5 — It reads test_baseline_honesty.py's text for four retired names (git log -S: never there) with a frozen-baseline control
- `test_no_module_carries_a_private_copy_of_either_loader` — criterion 1 — It name-matches load_mutant/load_script definitions story-029 folded away — with its control `test_each_folded_caller_carried_its_own_copy_at_the_baseline`
- `test_no_module_under_tests_still_defines_calls_or_imports_the_retired_helpers` — criterion 1 — story-029 deleted the four helpers; the practice is held by the construct scans — with its control `test_the_reading_above_finds_them_when_they_are_there`
- `test_the_control_that_accompanied_only_a_comparison_is_gone` — criterion 1 — story-029 deleted that control
- `test_the_copy_carries_the_history_and_not_what_the_runs_left` — criterion 4 — tests copy_repository; its one user fails without the history
- `test_the_copy_is_cloned_over_the_normal_transport` — criterion 4 — tests copy_repository; a wrong transport fails loudly
- `test_the_copy_is_isolated_from_its_source_and_starts_where_it_stood` — criterion 4 — As line 1255: tests copy_repository's isolation and sameness on built repositories
- `test_the_module_that_could_not_collect_at_the_baseline_collects_now` — criterion 5 — It runs pytest --collect-only on test_escalation_summary.py and checks a named test is listed
- `test_the_restated_story_026_comparison_names_the_same_commit_pair` — criterion 5 — Its second half reads test_baseline_resolution_is_single.py::test_the_shared_resolution_names_the_pair_the_deleted_mechanism_named's source (removed by the first sweep, so this would go red)
- `test_the_shared_module_carries_the_replacement_and_no_shim` — criterion 4 — tests conftest; every repository_file_at caller fails if it goes
- `test_the_shared_module_holds_the_one_reader` — criterion 4 — It reads conftest.py's text for the reader's definition and bound
- `test_the_shared_module_is_the_one_that_builds_them` — criterion 4 — It reads conftest.py (test code) to show the exempt module constructs and defines the loaders
- `test_the_shared_mutation_loader_takes_a_path_and_its_replacements` — criterion 4 — It checks conftest.load_mutant's signature and behaviour on a built file
- `test_the_shared_script_loader_takes_a_script_name` — criterion 4 — tests conftest.load_script; every caller fails if it breaks
- `test_the_split_fixture_builds_one_escalation_from_todays_coordinator_only` — criterion 5 — It reads test_escalation_summary.py's test and fixture source, today and at story-029's baseline
- `test_the_story_021_record_agrees_with_the_committed_archive_it_points_at` — criterion 3 — It reads only archived files (story-021-artifact-absorbed/evidence.json and the archive it points at), exactly as test_foreign_work_refusal.py::test_the_frozen_evidence_says_what_the_archive_says, which the first sweep removed as C3
- `test_the_suite_passes_without_any_recovered_module_being_made_runnable` — criterion 3 — It compares story-029's own merged commit range, checks a marker no module carries (a .yaml workflow name), and checks conftest.py text for a name that never existed here (4 for the conftest half)
- `test_the_superseded_name_matching_scan_is_gone` — criterion 1 — story-029 deleted story-016's name-matching scan
- `test_the_two_rules_are_stated_separately_and_neither_derives_the_other` — criterion 5 — It reads test_baseline_honesty.py's scan bodies, constants and prose
- `test_the_two_scans_exist_and_are_run_rather_than_inspected` — criterion 5 — It reads the bodies of test_baseline_honesty.py:615 and :860 for the scan call and "modules()"
- `test_this_files_reader_scan_leaves_these_alone` — criterion 4 — Negative-only: composed benign sources fed to this module's reads_a_files_text helper
- `test_this_files_scan_leaves_these_alone` — criterion 4 — Negative-only: composed benign sources fed to this module's builds_a_module helper
- `test_where_the_retired_names_still_occur_and_that_it_is_only_as_text` — criterion 1 — It pins which test modules still spell names story-029 retired; not drift-prone, since the construction and reader scans (BH:615/:860) hold the practice itself

### tests/test_harness_config.py

- `test_the_two_definitions_this_module_builds_differ` — criterion 4 — tests the module's built constants; a collision fails the listing and refusal tests

### tests/test_inspection.py

- `test_every_entry_this_suite_filed_went_to_a_queue_the_test_owns` — criterion 4 — It checks that the inspecting() helper files into a queue under tmp_path
- `test_no_inspection_in_this_module_runs_without_a_fake_runner` — criterion 5 — It reads its own module's source and holds its tests to naming a runner — with its control `test_that_scan_reports_a_call_that_would_have_invoked_a_model`
- `test_the_assist_prompt_no_longer_asks_for_a_story_request` — criterion 1 — story-094 removed the request for a story request; it never came back
- `test_the_field_a_value_is_supplied_for_is_one_the_shape_requires` — criterion 4 — It checks this module's SUPPLIED_WHEN_ABSENT and DROPPED_WHEN_ABSENT constants
- `test_the_fixture_check_reports_a_command_this_module_did_not_write` — criterion 4 — It is the same helper test as test_filed_query.py:564, here for scripts/l5-inspect
- `test_the_unlistable_queue_really_cannot_be_listed` — criterion 4 — It checks the unlistable_queue_target fixture
- `test_this_story_left_these_paths_alone` — criterion 4 — restated over a story the test builds

### tests/test_inspection_findings_reach_the_story.py

- `test_a_shipped_workflow_declares_the_inspection_on_a_prompted_stage` — criterion 4 — Its job is to keep 2946's parametrization over shipped_judging_prompts() from being empty
- `test_the_correction_pass_reenters_somewhere_other_than_the_judging_stage` — criterion 4 — It checks the fixture constant CORRECTION_ENTRY
- `test_the_fixture_declares_the_inspection_on_the_stage_that_judges` — criterion 4 — It checks that the fixture declares the inspection on the judging stage

### tests/test_mutation_controls.py

- `test_every_module_under_tests_including_conftest_is_unreported` — criterion 2 — runs honesty's mutation_controls over the same modules, conftest.py included, as tests/test_baseline_honesty.py::test_no_module_under_tests_mutates_a_pinned_revision — with its control `test_the_same_sweep_reports_a_directory_that_carries_one`
- `test_no_commit_sha_is_written_into_the_rules_module` — criterion 5 — It reads test_baseline_honesty.py's string constants and repository_file_at keywords; one named module — with its control `test_the_reading_for_a_pinned_sha_finds_one_when_it_is_there`
- `test_no_existing_rules_vocabulary_was_changed` — criterion 4 — holds the scans' word lists in tests/test_baseline_honesty.py, which are test code, to their story-031 values; the scans' own planted controls show whether a changed list still detects
- `test_no_existing_scan_was_widened_by_this_story` — criterion 3 — compares two frozen story-031 copies of tests/test_baseline_honesty.py and never reads today's — with its control `test_the_baseline_comparison_above_can_tell_two_sources_apart`
- `test_no_scan_draws_its_enforcement_from_another` — criterion 5 — It reads BH's scan bodies — with its control `test_the_reading_of_one_scan_calling_another_finds_it_when_it_is_there`
- `test_the_delivered_meta_assertion_governs_all_three_rules` — criterion 5 — It reads BH:1452's parametrization and BH:1416's constants and BH's limits prose
- `test_the_new_rule_states_what_it_does_not_cover` — criterion 5 — It reads BH's limits paragraph for the mutation rule — with its control `test_the_reading_of_a_limits_paragraph_goes_red_when_it_is_stripped`
- `test_the_prose_says_why_there_is_nowhere_this_rule_would_be_wrong` — criterion 5 — It reads BH's prose beside the rule
- `test_the_reading_for_a_pinned_sha_finds_one_when_it_is_there` — criterion 4 — The control of line 564 on a composed source; goes with its check
- `test_the_reading_of_a_limits_paragraph_goes_red_when_it_is_stripped` — criterion 5 — A stripped rendering of BH (test code), the control of line 649; it goes with its check
- `test_the_reading_of_one_scan_calling_another_finds_it_when_it_is_there` — criterion 4 — The control of line 608 on a composed source
- `test_the_recovered_text_is_the_pre_repair_text_and_not_todays` — criterion 4 — It checks a history fixture says what it claims
- `test_the_scan_takes_a_source_and_a_module_and_returns_flag_records` — criterion 4 — It reads BH's source for the scan's signature and checks the Flag record's fields; its planted input is the same source line 243 plants

### tests/test_no_target_stack_in_harness_source.py

- `test_the_throwaway_root_reports_what_this_repository_does` — criterion 4 — It checks that the throwaway fixture is a faithful copy

### tests/test_no_test_bounds_the_machine.py

- `test_a_child_that_never_announces_itself_is_inconclusive` — criterion 4 — Drives tests/test_pty_drain.py's start_child helper with a child that cannot announce
- `test_a_command_that_backgrounds_no_child_is_inconclusive` — criterion 4 — Drives tests/test_command_transport.py's spawned_child_pid (a test helper) against a pid file nothing wrote
- `test_a_command_that_backgrounds_no_child_is_inconclusive_for_each_seam` — criterion 4 — Drives spawned_child_pid of test_filed_query.py, test_brief_fetch.py and test_a_planned_story_is_published_onto_its_item.py (test helpers)
- `test_a_kill_that_came_back_after_the_childs_sleep_is_inconclusive` — criterion 4 — Drives six other modules' the_kill_landed_before_the_child_could_write helpers
- `test_a_pid_file_the_redirect_only_opened_is_inconclusive` — criterion 4 — Drives the same helper against an empty pid file
- `test_a_query_command_that_never_answers_makes_the_heard_half_inconclusive` — criterion 4 — Drives the same module's answer_that_got_to_be_heard helper
- `test_a_run_at_the_ceiling_exits_zero` — criterion 4 — The ceiling hook's not-firing answer on a suite the test builds - precision of a helper in tests/machine_load.py, not a planted control; a ceiling firing at MAX_INCONCLUSIVE reddens runs rather than passing them
- `test_a_session_that_never_writes_is_inconclusive` — criterion 4 — Drives tests/test_plan_commit.py's wait_for_the_session_to_write helper
- `test_a_sync_command_that_never_finishes_makes_the_landing_half_inconclusive` — criterion 4 — Drives tests/test_config_keys_are_obeyed.py's entry_that_got_to_land helper
- `test_each_not_about_the_bound_helper_hands_the_fixture_exactly_the_harness_default` — criterion 4 — Tests tests/test_config_keys_are_obeyed.py's not_about_the_*_bound helpers
- `test_every_bound_constant_the_table_names_is_one_the_module_declares` — criterion 5 — Reads constants of tests/test_config_keys_are_obeyed.py and calls its helpers
- `test_every_configured_bound_proof_is_about_the_bound_or_runs_under_the_default` — criterion 5 — Holds one named test module (tests/test_config_keys_are_obeyed.py) to a configured-bound rule - not a scan; a proof left under the tight bound fails loudly on a slow machine, it cannot pass vacuously
- `test_no_proof_node_reaches_an_inconclusive_route` — criterion 5 — Reads the source of tests/test_config_keys_are_obeyed.py's KEY_PROOFS test functions (named tests); a proof node reporting inconclusive would redden that module's pristine-copy control loudly
- `test_the_halves_beside_each_missed_precondition_cannot_skip` — criterion 5 — Reads the source of four named tests in tests/test_config_keys_are_obeyed.py, and its two value checks are what two of those named tests assert themselves (tests/test_config_keys_are_obeyed.py:2071, :2288)
- `test_the_helper_is_where_the_route_is_and_is_exempt_for_that_reason` — criterion 4 — Checks this module's HELPER_FILE exemption (true by construction, lines 84 and 900-901) and that tests/machine_load.py's inconclusive_error carries INCONCLUSIVE_PREFIX - test code
- `test_the_helper_table_covers_every_runner_in_the_rule` — criterion 4 — Checks two constants of this module agree
- `test_the_proof_node_reader_finds_every_node` — criterion 5 — Premise of 1595 over the same named tests
- `test_the_proof_node_reader_reports_a_node_routed_through_either_route` — criterion 5 — Planted control of 1595's check, which reads only named test functions; goes with it
- `test_the_rule_accepts_a_proof_on_either_side_and_a_call_that_runs_nothing` — criterion 5 — Precision of 1427's helper on built sources; goes with it
- `test_the_rule_reports_a_proof_that_neither_names_its_bound_nor_configures_the_default` — criterion 5 — Planted control of 1427's check, which reads only a named test module; goes with its check
- `test_the_rule_sees_a_test_behind_every_runner_in_the_table` — criterion 5 — Premise of 1427 over the same named module; goes with it
- `test_the_rule_sees_the_skips_the_suite_does_carry` — criterion 5 — Its only job is to show 905's per-module absence has something to check (the reader finds the suite's declared skips)
- `test_the_two_runs_differ_only_in_how_many_were_inconclusive` — criterion 4 — Checks build_suite writes the same conftest twice (one constant, cannot differ) and repeats 1693's and 1708's verdicts on identically built suites

### tests/test_no_test_reads_the_harness_records_this_repository_tracks.py

- `test_every_declared_reader_exists_and_says_why_its_answer_cannot_move` — criterion 4 — Checks DECLARED_RECORD_READERS (a test constant) names existing files with non-empty reasons; a missing file already fails 251's equality
- `test_the_scan_has_a_tracked_record_directory_to_look_for` — criterion 5 — Its only job is to show 251/324/330 have something to look for; two of its three assertions hold by the construction at lines 84-86
- `test_the_scan_leaves_these_alone` — criterion 4 — Precision of the scan helper on built benign sources - not a planted control; an over-reporting scan reddens 251 on any real module of that shape

### tests/test_one_defect_found_on_several_attempts_is_filed_once.py

- `test_the_three_readings_are_three_identities_and_all_about_the_change` — criterion 4 — It checks the READINGS fixtures

### tests/test_one_rule_resolves_the_remote.py

- `test_plan_commit_defines_neither_of_the_functions_it_gave_up` — criterion 1 — story-200 removed both functions

### tests/test_opportunistic_sweep.py

- `test_the_docstrings_this_story_makes_false_no_longer_say_it` — criterion 1 — Guards that two sentences story-092 retired ("No sweep runs inside a story run" in orchestration/outbox.py, "the only drain site the harness ships" in scripts/l5-sync) stay absent - removed wording, stale facts rather than a rule an agent drifts back toward
- `test_the_search_for_the_retired_sentence_can_find_it` — criterion 1 — Planted control of 1092's check; goes with its check
- `test_the_unlistable_queue_really_cannot_be_listed` — criterion 3 — it has no assertion, so it can only pass or skip

### tests/test_outbox.py

- `test_the_coordinator_is_imported_below_module_scope` — criterion 4 — the second control of test_the_outbox_has_no_module_scope_import_of_the_coordinator, which goes; it exercises that check on planted input and backs nothing once it goes
- `test_the_outbox_has_no_module_scope_import_of_the_coordinator` — criterion 2 — test_importing_the_outbox_does_not_pull_the_coordinator_in fails for any module-scope import of it — with its control `test_the_scan_reports_a_planted_module_scope_import`
- `test_the_scan_separates_naming_the_queue_from_naming_the_seam` — criterion 4 — Its distinct half checks the helper modules_reaching_the_outbox stays silent on a module naming only the seam — a non-violation built for the test
- `test_the_unwritable_queue_really_cannot_be_written_to` — criterion 4 — A premise check of the unwritable_queue fixture ("The control for every assertion that uses that fixture")

### tests/test_pass_grants_expire_with_the_pass.py

- `test_every_shipped_definition_contributes_a_verifier_prompt` — criterion 4 — It checks that the reused helper shipped_verifier_prompts (tests/test_repair_pass.py:1878) returns one prompt per shipped workflow, and that each is a file
- `test_the_directory_shaped_findings_are_ones_a_bound_would_refuse` — criterion 4 — It checks that this module's directory-shaped fixture findings are ones a bound would refuse
- `test_the_plain_findings_carry_no_extension_and_one_is_blocked` — criterion 4 — It checks SEALED_PLAIN and UNSEALED_PLAIN
- `test_the_premises_of_the_two_sequences` — criterion 4 — tests the module's constants; the two sequences assert exact calls and fail if they are wrong

### tests/test_plan_assignment_refusal.py

- `test_every_artifact_this_file_uses_is_what_it_claims_to_be` — criterion 4 — Its docstring says "The refusal tests below would pass on an artifact nothing objects to": it is a premise check of the CONFLICTING, REASSIGNED and GRANTED artifacts
- `test_the_fixture_workflow_is_one_this_repository_does_not_ship` — criterion 4 — tests the module's constants and fixture
- `test_the_three_paths_this_section_uses_are_what_it_assumes` — criterion 4 — tests the module's constants; the grant tests fail if they are wrong
- `test_the_two_roots_this_section_uses_are_what_it_assumes` — criterion 4 — tests the module's roots fixture; the wording tests that use it fail if it is wrong
- `test_the_workflow_this_file_reads_still_has_something_to_say` — criterion 4 — It checks the module's own derived constants and fixture paths

### tests/test_plan_commit.py

- `test_the_old_script_did_not_commit_which_is_what_this_story_changed` — criterion 4 — It runs the pre-story l5-plan fixture with this module's stub to show that the stub and the Planning fixture commit nothing, which tests test helpers — with its control `test_the_argument_list_handed_to_claude_is_what_the_exec_passed`

### tests/test_plan_run_offer.py

- `test_the_rendered_planner_prompt_no_longer_prints_the_run_command` — criterion 1 — story-059 removed the run command from the planner prompt
- `test_this_module_never_starts_the_shipped_l5_run` — criterion 5 — It reads its own source for a line naming the shipped scripts/l5-run, so it checks how this one module's tests are written; that is one named module, not a suite-wide scan

### tests/test_plan_time_validation.py

- `test_every_defect_this_file_uses_is_actually_defective` — criterion 4 — Its docstring says "Otherwise a refusal test could pass on an artifact nothing objects to": it is a premise check of the module's DEFECTS data and its valid control artifact
- `test_reasoned_reasons_every_bare_entry_and_only_those` — criterion 4 — tests the reasoned() text helper; the tests that use it fail if it stops adding reasons
- `test_the_pre_story_harness_has_no_plan_validation_module` — criterion 5 — Its docstring says "the control above is only a control if the old code really is old", so it is a premise check of test_the_pre_story_script_committed_the_failing_artifact (2610)
- `test_the_scope_reason_defects_differ_from_the_control_in_the_one_entry_alone` — criterion 4 — An "anchor" checking that two DEFECTS entries differ from the control artifact only in the do_not_modify line, and that only the scope-reason reader reports them
- `test_the_story_222_defects_add_their_entry_to_the_control_and_nothing_else` — criterion 4 — The same kind of anchor for STORY_222_DEFECTS: each adds its entry to the control and only its own class reports it
- `test_the_synthetic_pair_differs_in_nothing_but_its_sense` — criterion 4 — An "anchor" checking the module's synthetic BOTH_SENSES constant (one prefix, two distinct stages that the repository does not ship)
- `test_the_workflow_this_file_reads_still_has_something_to_say` — criterion 4 — It checks the module's own constants derived from the shipped workflow (RESTRICTIONS, RESTRICTION, CONFINEMENT, UNRESTRICTED_STAGE, UNDEFINED_STAGE)
- `test_this_section_names_no_stage_and_no_restricted_prefix` — criterion 5 — It reads this module's own source (VALIDATION_FILE) and scans the quoted-span section's test code for shipped stage names and prefixes, which checks how other tests are written

### tests/test_planner_injection.py

- `test_l5_assist_is_unchanged` — criterion 4 — Restated over constructed stories: it tests this module's _unchanged_by_story_008 (a story_diff wrapper) on built histories
- `test_no_committed_story_artifact_was_edited` — criterion 4 — As line 458, with the MD narrowing
- `test_the_definitions_this_story_injects_are_unchanged` — criterion 4 — Restated over constructed stories through _unchanged_by_story_009
- `test_the_frozen_snapshots_still_carry_the_name_they_were_written_with` — criterion 4 — It checks three files under tests/history-fixtures/ still carry the old name: the control of line 780, and its subject is test data
- `test_the_retired_placeholder_name_is_gone_from_the_template` — criterion 1 — Its absence half guards a placeholder name story-106 renamed away (a braced reintroduction is caught by :838's leftover-placeholder check); its presence half repeats :701 (2) — with its control `test_the_frozen_snapshots_still_carry_the_name_they_were_written_with`
- `test_the_story_schema_is_unchanged` — criterion 4 — As line 458
- `test_the_workflow_defines_the_four_expected_stages` — criterion 5 — A separate anchor whose docstring says its job is to keep the tests below from passing on an empty workflow; its deployed half is a typed copy of shipped stage names and restrictions, which the end-to-end case already guards

### tests/test_planner_receives_the_standards.py

- `test_each_later_story_started_where_the_one_before_it_left_the_statements` — criterion 3 — as above
- `test_each_statement_extends_the_one_the_base_commit_carried` — criterion 3 — reads the workflow definitions at stories 171, 172 and 174's own commits
- `test_each_story_changed_nothing_in_a_definition_but_its_statement` — criterion 3 — as above — with its control `test_the_comparison_reports_a_definition_whose_budget_moved`
- `test_inspection_defines_no_standards_reader_of_its_own` — criterion 1 — story-171 removed the Inspector's own standards reader
- `test_story_171_is_this_modules_own_story` — criterion 3 — premise of the frozen-range group below, which resolves fixed commits
- `test_story_172_took_the_permission_out_of_the_refactor_statement` — criterion 3 — as above
- `test_the_category_search_is_silent_on_an_ordinary_use_of_the_same_word` — criterion 4 — It checks the helper categories_named_by (conftest.kinds_used_by) stays silent on ordinary-word questions the test builds — a helper's answer on built input, not a planted violation
- `test_the_file_search_is_silent_on_a_slashed_pair_of_ordinary_words` — criterion 4 — The same shape for paths_named_by: silence on slashed word pairs the test builds (a helper on built input); its real-file half repeats 1750's BRIEF_SCHEMA_REL plant
- `test_the_old_rule_answers_yes_for_both_shipped_workflows` — criterion 4 — It asserts what some_stage_may_create_under — the rule story-171 wrote and story-172 replaced, which nothing ships — answers for the shipped renderings ("Why the rule changed, held rather than remembered"): the behaviour of a test helper — with its control `test_the_old_rule_can_answer_no_and_still_disagrees_with_the_new_one`
- `test_the_process_list_no_longer_instructs_a_reading_of_the_standards_directory` — criterion 1 — story-171 removed the instruction; the replacement is held by test_the_process_list_says_the_standards_are_rendered_below
- `test_the_reader_recovers_the_facts_the_coordinator_derives` — criterion 4 — It checks the module's readers restriction_facts/dashed_items recover, for each shipped definition, what stage_restrictions derived ("Control for every reading below") — a helper's correctness
- `test_the_recovered_template_is_the_text_before_the_widening` — criterion 4 — A premise check of the helper planner_template_before_this_story ("Everything below leans on this recovery, so it is asserted rather than assumed")
- `test_the_resolution_reports_a_story_that_did_touch_those_prompts` — criterion 4 — exercises only conftest's story helpers on a history the test builds
- `test_this_story_left_the_selector_and_inspector_prompts_alone` — criterion 3 — compares story-171's own commits — with its control `test_the_resolution_this_story_is_bounded_at_sees_what_it_changed`

### tests/test_planning_declares_how_hard_it_thinks.py

- `test_this_story_left_the_seam_the_definitions_and_the_configuration_alone` — criterion 3 — compares story-210's own two commits — with its control `test_the_same_comparison_tells_a_story_that_touched_them_apart`

### tests/test_prompt_workflow_ownership.py

- `test_an_arrangement_that_respects_the_convention_reports_nothing` — criterion 2 — Each planted control (223-268) asserts exactly its one problem kind over an arrangement that differs from this one in one thing, so a rule reporting anything over the clean arrangement fails them too
- `test_the_rules_name_no_prompt_no_stage_and_no_workflow` — criterion 4 — It reads the source of this module's own rule helpers (workflow_prefix, prompts_named_by, owners, ownership_problems) for shipped names
- `test_the_shipped_arrangement_is_worth_checking` — criterion 4 — It is a premise test whose job is to show that 173 has a single-owner prompt and a shared prompt to tell apart

### tests/test_pty_drain.py

- `test_a_child_silent_then_exiting_is_drained_to_its_true_status` — criterion 4 — tests drain — with its control `test_a_teardown_that_gives_up_after_silence_misses_the_rest`
- `test_every_existing_call_site_still_calls_the_teardown_unchanged` — criterion 4 — tests drain's signature; every caller fails on a change
- `test_no_importer_carries_its_own_copy_of_the_teardown` — criterion 5 — It reads the source of each test module that imports drain and asserts none defines its own drain, i.e. what other test modules define — with its control `test_a_module_that_copied_the_teardown_is_reported`
- `test_the_interrupt_test_still_asserts_exactly_the_one_artifact` — criterion 5 — It reads the same interrupt test's source and asserts its committed-paths assertion is exactly [".harness/stories/story-900.yaml"] — with its control `test_a_widened_artifact_assertion_is_reported`
- `test_the_interrupt_test_still_asserts_the_signals_status_and_no_other` — criterion 5 — It reads the source of tests/test_plan_commit.py::test_an_interrupt_still_commits_what_was_written_and_exits_130 and asserts its status assertions admit exactly 130, i.e. what another test asserts — with its controls `test_a_widened_status_assertion_is_reported`, `test_a_removed_status_assertion_is_reported`
- `test_the_shipped_teardown_closes_the_master_only_after_reaping` — criterion 4 — tests drain — with its controls `test_a_child_registering_after_announcing_writes_nothing_as_it_exits`, `test_the_pair_differs_only_in_which_side_of_the_announcement_it_registers`
- `test_the_shipped_teardown_reads_back_the_signals_own_status` — criterion 4 — tests drain, the teardown helper in tests/test_plan_commit.py — with its control `test_a_teardown_that_closes_the_master_early_substitutes_the_status`
- `test_the_terminal_driven_modules_import_the_shared_teardown` — criterion 5 — It asserts DRAIN_IMPORTERS is non-empty so that 753's parametrization has modules to look at, which is a premise check of another test

### tests/test_refactor_workflow.py

- `test_the_prompt_pathspecs_report_over_a_story_that_did_edit_one` — criterion 3 — reads story-066's own commits
- `test_this_story_changed_no_prompt_that_existed_before_it` — criterion 3 — compares story-070's own commits
- `test_this_story_edited_no_story_artifact` — criterion 3 — compares story-070's own commits — with its controls `test_the_resolution_this_story_is_bounded_at_sees_what_it_changed`, `test_the_resolution_reports_a_story_that_did_touch_those_paths`
- `test_this_story_left_the_story_workflow_definition_exactly_as_it_was` — criterion 3 — compares story-070's own commits

### tests/test_refused_edit_is_reverted.py

- `test_the_added_coverage_passes_before_and_after_the_module_change` — criterion 4 — It runs the fixture's coverage against both module versions in scratch trees

### tests/test_repair_pass.py

- `test_the_categories_route_to_more_than_one_stage_and_none_to_the_verifier` — criterion 4 — tests the module's fixture
- `test_the_declaration_names_no_entry_stage_of_its_own` — criterion 4 — It asserts the module's literal repair_pass declaration carries no stage and a budget of at least two, and that the correction declaration carries one — properties of constants under tests/
- `test_the_granted_files_are_outside_the_writing_stages_confinement` — criterion 4 — tests the module's fixture; the grant cases fail if the files were not governed
- `test_the_undeclared_category_really_is_undeclared` — criterion 4 — tests the module's constants; the escalation cases fail if it were declared

### tests/test_required_output_freshness.py

- `test_the_rewrite_really_was_byte_identical` — criterion 4 — It compares the bytes two fixture runs left

### tests/test_rerun_refusal.py

- `test_reverting_the_repointed_story_020_assertion_re_breaks_it` — criterion 3 — compares frozen story-020 copies; its one live half fails only if _complete were restored to its pre-story-020 text
- `test_the_extraction_is_the_only_edit_the_story_made_to_complete` — criterion 3 — compares only frozen story-027 copies

### tests/test_resume_guard.py

- `test_the_separate_root_leg_is_unchanged_character_for_character` — criterion 3 — compares only frozen story-034 copies
- `test_the_story_did_not_move_where_the_harness_revision_is_recorded` — criterion 3 — compares only frozen story-034 copies

### tests/test_retained_suite_runs.py

- `test_the_fixture_really_makes_two_suite_runs` — criterion 4 — Its docstring calls it "the premise every case in this section rests on"
- `test_the_scan_has_modules_to_scan` — criterion 5 — It holds another test's parametrization: 600's ORCHESTRATION_MODULES must be non-empty and include story_coordinator.py

### tests/test_retry_history.py

- `test_no_union_keyword_appears_anywhere_in_the_schema` — criterion 2 — this module's test_the_schema_uses_only_the_keywords_the_validator_supports flags every unsupported keyword, unions included
- `test_the_reader_that_injects_the_guidance_is_unchanged` — criterion 4 — as above
- `test_the_retry_guidance_schema_is_unchanged` — criterion 4 — restated over a story the test builds, it exercises only conftest's story helpers — with its control `test_the_unchanged_assertions_above_can_fail`

### tests/test_retry_routing.py

- `test_every_stage_that_can_receive_a_retry_declares_the_placeholders` — criterion 4 — The templates it reads under harness_root are written by conftest.materialize_workflow with conftest.built_stage_prompt (harness_root fixture, :330-337
- `test_no_schema_file_was_added_or_removed_for_this_story` — criterion 2 — tests/test_schema_validator.py::test_shipped_schemas_are_exactly_the_named_ones compares the manifest and the directory as sorted lists
- `test_the_two_categories_do_not_route_to_the_same_stage` — criterion 4 — Its run assertion `recorded == DESTINATIONS` (:516) repeats test_a_failed_verification_routes_to_the_stage_its_category_names's per-category check (:495)
- `test_the_workflow_declares_no_ceiling_of_its_own` — criterion 1 — story-028 replaced on_failure's retry_stage and max_retries with retry_routing

### tests/test_revert_baseline.py

- `test_reverting_the_repair_of_the_run_created_file_fails_the_suite` — criterion 4 — The premise under 695 ("Without the second half
- `test_the_function_appended_to_the_run_created_file_needed_no_change` — criterion 4 — Runs a scratch suite built from this module's fixture constants to show the appended function passes before and after - a fixture premise (the first sweep removed the same shape as C4 at test_stage_baseline.py:650/665)
- `test_the_old_head_baseline_cannot_restore_a_file_created_during_the_run` — criterion 3 — checks a behaviour no shipped code has any longer, using only git and this module's helpers
- `test_this_story_edited_no_story_artifact_and_no_schema_inventory` — criterion 4 — restated over a story the test builds

### tests/test_revert_check.py

- `test_reverting_the_repair_fails_the_suite_and_reverting_nothing_passes` — criterion 4 — It shows that this module's forced_repair fixture really is forced
- `test_the_added_test_passes_against_the_module_before_and_after` — criterion 4 — It runs the fixture constants ADDED_COVERAGE, APP_AT_HEAD and APP_ADDITIVE in scratch trees and touches no shipped code
- `test_the_addition_in_that_set_was_not_forced_by_anything` — criterion 4 — It shows that the mixed_set fixture's test_extra.py addition (`assert 2 + 2 == 4`) is unforced
- `test_the_addition_inside_that_file_needed_no_change_to_pass` — criterion 4 — It runs INDEPENDENT_COVERAGE against APP_AT_HEAD in a scratch tree, so it tests fixture data only
- `test_the_substituted_command_really_cannot_be_split` — criterion 4 — It runs shlex.split over this module's nomination constants
- `test_this_story_edited_no_story_artifact` — criterion 4 — restated over a story the test builds

### tests/test_run_announces_its_workflow.py

- `test_the_two_definitions_this_module_builds_can_be_told_apart` — criterion 4 — tests the module's built constants; a collision fails the not-in assertions that use them

### tests/test_schema_directed_parsing.py

- `test_no_module_or_test_still_calls_the_removed_helpers` — criterion 1 — story-005 removed the three line-prefix helpers
- `test_the_corpus_discovery_finds_files_so_the_corpus_test_cannot_pass_on_zero` — criterion 5 — checks that the corpus test's own input is not empty, a premise the corpus discovery now asserts where it is built
- `test_the_line_prefix_helpers_are_gone_from_the_coordinator` — criterion 2 — tests/test_story_coordinator.py::test_exactly_one_mechanism_reads_a_story_artifact asserts the same three names absent

### tests/test_schema_inventory_location.py

- `test_adding_a_schema_requires_editing_only_schemas_and_nothing_under_tests` — criterion 5 — Runs six named tests in a copy with a schema added and checks they pass and the copied test files are unchanged - a property of how those tests are written, which 305's scan enforces suite-wide
- `test_both_inventory_tests_compare_by_equality_and_neither_was_relaxed` — criterion 5 — Reads the source of two named tests (test_schema_validator.py, test_artifact_schemas.py) for containment operators; the planted controls 463/472/485 already show both fail in both directions
- `test_every_file_differing_under_tests_is_accounted_for` — criterion 3 — reads only the frozen story-013 tree record
- `test_no_schema_was_added_removed_or_edited_and_only_the_manifest_appeared` — criterion 3 — reads only the frozen story-013 tree record
- `test_the_archive_itself_was_not_edited_by_this_story` — criterion 4 — restated over a story the test builds
- `test_the_archived_vacuous_copy_was_not_restored_as_this_story_validation` — criterion 1 — Guards that the exact text story-015 reset (the archived vacuous story-013 validation) never reappears under tests/ - removed content, not a rule an agent drifts toward
- `test_the_demonstration_above_would_have_noticed_a_tests_edit` — criterion 5 — Control for 520's byte comparison over the test's own copy; goes with 520
- `test_the_implementer_added_no_test_function` — criterion 3 — reads only frozen story-013 copies — with its control `test_the_added_no_test_function_check_can_fail`
- `test_the_implementer_changed_only_the_inventory_bound_assertions` — criterion 3 — as above
- `test_the_implementer_created_no_file_under_tests` — criterion 3 — as above
- `test_the_only_exempted_shape_is_the_per_prompt_injection_map` — criterion 5 — Counts the per-prompt schema lists in tests/test_context_assembler.py (exactly two) and tests 305's exemption helper on built strings
- `test_the_pristine_copy_runs_the_real_checks_green` — criterion 5 — Runs six named tests of test_schema_validator.py/test_artifact_schemas.py in an unmutated copy and pins their parametrized pass count (2 x len(SHIPPED)) - a premise-only test of other tests
- `test_the_restoration_check_can_fail` — criterion 1 — Control for 833 that retypes 833's comparison inline over a tmp copy; goes with 833
- `test_the_shared_baseline_resolution_is_what_this_file_uses` — criterion 5 — Runs test_baseline_honesty's history_reads, flagged_calls and git_text_reads over this module's own source, which the suite-wide scans already read
- `test_the_supported_keyword_subset_is_unchanged` — criterion 3 — Its question - did story-013 change SUPPORTED_KEYWORDS/ANNOTATION_KEYWORDS - is settled (the fixture is story-013's baseline)
- `test_this_story_changed_nothing_outside_its_scope` — criterion 4 — restated over a story the test builds — with its control `test_the_scope_assertion_above_can_fail`

### tests/test_self_routing_retry.py

- `test_every_budget_that_is_not_the_common_one_records_why` — criterion 4 — runs the module's own checker over the module's own workflow literal; the rule over the shipped workflow lives in tests/test_shipped_workflow_is_valid.py — with its control `test_the_same_check_reports_an_outlier_with_its_reason_removed`
- `test_every_failure_class_the_schema_declares_is_accounted_for` — criterion 5 — It checks what this module's parametrized tests hold — that FAILURE_IDS plus NON_MECHANICAL_FAILURES equal the shipped schema's failure enum — so the parametrizations name every class
- `test_every_mechanical_failure_is_reachable_at_some_budgetless_stage` — criterion 5 — It checks what another test holds: that BUDGETLESS_CASES, the parametrization of test_a_stage_declaring_no_budget_escalates_on_every_mechanical_failure (769), covers every class in FAILURE_IDS
- `test_every_workflow_stage_template_carries_the_placeholder_once` — criterion 4 — The templates it reads are written by conftest.materialize_workflow with conftest.built_stage_prompt (BUILT_PROMPT_FIELDS carries self_route_result, tests/conftest.py:1998), so it checks a conftest helper's output, not a shipped prompt
- `test_some_stage_declares_room_for_more_than_one_self_route` — criterion 5 — It checks what two other tests hold: that DEEP_BUDGETS, the parametrization of 967 and 993, is non-empty
- `test_the_schema_appears_in_no_stages_schemas_map` — criterion 3 — reads only the module's own workflow literal, which names no such schema
- `test_the_shape_this_section_drives_is_the_shape_the_workflow_declares` — criterion 4 — It asserts properties of constants derived from the module's own WORKFLOW literal (RECORDING, OTHER_RECORDER, their order, GOVERNED_PREFIX), nothing shipped
- `test_the_workflow_this_file_reads_still_has_something_to_say` — criterion 4 — It asserts properties of the module's own WORKFLOW literal and the constants derived from it (a budgeted and a budgetless stage, the retry route reaching the budgeted one, an output to skip), nothing the repository ships

### tests/test_shared_baseline_resolution.py

- `test_a_committed_story_resolves_to_its_run_commit_and_that_commits_parent` — criterion 4 — It checks conftest.story_commit_range returns the run commit and its parent on a built history
- `test_a_path_with_no_history_raises_rather_than_answering` — criterion 4 — It checks the three resolvers refuse a never-committed path in a built repository
- `test_a_re_added_validation_file_still_resolves_to_the_oldest_addition` — criterion 4 — tests conftest.story_commit_range on a history the test builds
- `test_a_repaired_assertion_fails_when_its_story_violates_its_subject` — criterion 5 — As line 775, the violating half
- `test_a_repaired_assertion_passes_when_its_story_respects_its_subject` — criterion 5 — It runs the scope helpers of three other test modules (via UNCHANGED_HELPER) on built histories
- `test_an_uncommitted_validation_file_compares_the_working_tree_to_head` — criterion 4 — It checks story_commit_range/story_diff answer HEAD-against-working-tree for an uncommitted file on a built repository, which is test-helper behaviour
- `test_every_repaired_subject_is_covered_here` — criterion 5 — It holds this module's SUBJECTS table to string literals read out of three named test modules' source
- `test_exactly_one_module_is_exempt_and_the_exemption_is_stated` — criterion 4 — It pins test_baseline_honesty.EXEMPT_MODULES to a literal and checks conftest.py's text and the scanned/exempt partition, all test code
- `test_function_source_at_recovers_a_decorated_function_across_a_rename` — criterion 4 — It checks conftest.function_source_at keeps decorators across a built rename
- `test_no_per_story_validation_file_is_exempt` — criterion 4 — It checks conftest.STORY_ORIGINS is a subset of test_baseline_honesty.scanned_modules(), a test constant against a test helper
- `test_no_repaired_assertion_changed_its_subject_or_its_strictness` — criterion 5 — It diffs three named test modules against their pre-repair fixtures for test names, guarded paths and diff_filter values
- `test_no_repaired_file_carries_its_own_copy_of_the_resolution` — criterion 5 — It reads the source of three named test modules (test_stage_output_ownership, test_planner_injection, test_attempt_archiving) for subprocess git diff/log/show calls
- `test_repository_file_at_reads_a_renamed_paths_text_at_its_own_name` — criterion 4 — It checks conftest.repository_file_at on a built rename history, with a mutant of conftest as its control; the break is to test code, so this is a helper test, not a planted control
- `test_revision_carrying_requires_the_needles_on_one_line` — criterion 4 — It checks conftest.revision_carrying on a built history
- `test_revision_carrying_skips_the_commit_that_removed_the_path` — criterion 4 — tests a conftest resolver; the failure it guards is a raise, which fails its callers
- `test_story_011s_validation_file_is_unflagged_and_unchanged_by_this_story` — criterion 4 — both halves test test helpers already held elsewhere
- `test_that_comparison_reports_a_repaired_test_that_was_deleted` — criterion 5 — The control of line 1350, renaming a test out of a named module's source; it goes with its check
- `test_the_archived_story_013_copy_was_not_restored_or_edited` — criterion 1 — It guards that no tests/*.py equals the archived story-013 copy story-015 removed (not a drift-prone rule: a restored copy carries root HEAD calls the suite-wide scan BH:365 flags), plus a conftest.story_diff check on built histories (4)
- `test_the_checks_module_states_the_narrow_class_it_covers` — criterion 5 — It reads test_baseline_honesty.py's module docstring for "narrow" and "does not"
- `test_the_five_resolvers_keep_their_signatures` — criterion 4 — as above
- `test_the_live_suite_carries_no_dishonest_baseline` — criterion 2 — runs flagged_calls over the same modules as tests/test_baseline_honesty.py::test_no_module_in_the_suite_resolves_a_dishonest_baseline — with its controls `test_the_check_flags_each_merged_instance_recovered_from_history`, `test_the_check_flags_story_013s_archived_instance`, `test_all_five_known_instances_are_caught_and_the_repairs_are_clean`
- `test_the_narrowed_assertions_still_catch_a_rewritten_execution_record` — criterion 5 — It runs other test modules' scope helpers (_no_committed_story_artifact_edited, _unchanged_by_story_008) on built histories to show they can fail
- `test_the_narrowing_permits_exactly_the_storys_own_new_artifact` — criterion 5 — It checks conftest.constructed_story(violation="add") really adds a record and that two other modules' helpers let it through, so its subject is test code
- `test_the_raise_is_not_swallowed_by_the_diff_helper` — criterion 4 — It checks story_diff propagates story_commit_range's raise, which is test-helper behaviour
- `test_the_recovered_pre_repair_sources_are_the_pre_repair_sources` — criterion 4 — tests this module's fixtures; the planted controls that use them fail if they are wrong
- `test_the_repaired_assertions_pass_on_this_repository` — criterion 5 — It calls eleven test functions from three other test modules directly
- `test_the_resolution_lives_in_one_place_and_takes_a_repository` — criterion 4 — tests conftest helpers' signatures; every caller fails on a breaking change
- `test_the_resolution_raises_rather_than_degrading_on_a_truncated_history` — criterion 4 — It checks story_commit_range raises on a shallow clone of a built repository, which is test-helper behaviour
- `test_the_resolution_raises_when_the_adding_commit_is_the_root_commit` — criterion 4 — It checks story_commit_range raises when the adding commit has no parent, on a built repository
- `test_the_resolvers_survive_a_squash_that_makes_a_pinned_revision_unreachable` — criterion 4 — It checks repository_file_at and revision_carrying on a built squashed clone
- `test_the_run_commit_is_not_a_later_planning_or_hotfix_commit` — criterion 4 — It checks that conftest.story_commit_range returns the oldest add commit on a history the test builds, which is test-helper behaviour
- `test_the_same_violation_is_invisible_to_the_baseline_this_story_removed` — criterion 4 — It checks git diff HEAD is empty while conftest.constructed_story_diff is not, on a built history
- `test_the_scanned_set_is_discovered_by_globbing_and_cannot_be_empty` — criterion 4 — A separate premise check that scanned_modules() is non-empty and equals the glob
- `test_the_suite_still_has_the_tests_the_repaired_files_shipped_with` — criterion 5 — It reads three named test modules for the test names their origins shipped and for skip markers — with its control `test_that_comparison_reports_a_repaired_test_that_was_deleted`
- `test_the_throwaway_repository_tests_are_unflagged_by_the_scanner` — criterion 5 — It reads six named test modules' source and asserts the baseline scanner flags nothing; for the five non-exempt ones the suite-wide scans (TSBR:1015, BH:365) already fail in every such case, and conftest.py is exempt test code
- `test_this_story_changed_nothing_outside_its_scope` — criterion 4 — restated over a story the test builds — with its control `test_the_scope_assertion_above_can_fail`

### tests/test_shipped_workflow_is_valid.py

- `test_a_built_workflow_carries_only_what_it_was_asked_for` — criterion 4 — It tests that conftest's builder (build_workflow, workflow_stage) emits only the keys it is asked for
- `test_a_built_workflow_materializes_into_a_root_a_run_can_load` — criterion 4 — tests conftest's materialize_workflow; every module running a built workflow fails if it breaks
- `test_a_declared_ceiling_is_recorded_where_a_reader_meets_the_number` — criterion 4 — It tests the module's ceiling_declarations and ceilings_with_no_reason_stating_them helpers on a definition the test built: both ceilings are found and none is reported
- `test_a_route_pointing_at_no_stage_is_refused_by_the_builder` — criterion 4 — It tests the builder's refusal of a StageRef past the last stage
- `test_a_workflow_change_moves_this_module_and_not_a_mechanism_module` — criterion 5 — Its docstring calls it "the demonstration" of story-048's conversion
- `test_every_artifact_schema_the_shipped_stages_name_is_in_the_inventory` — criterion 2 — test_every_shipped_definition_names_prompts_and_schemas_that_exist[story-workflow] (390) requires every schema a shipped stage names to be in schema_validator.shipped_schemas(), the manifest, and it fails in every case this one does
- `test_the_builder_assembles_a_workflow_without_reading_anything` — criterion 4 — It tests that conftest's build_workflow reads no file, with every route to the filesystem closed by this module's no_filesystem fixture — with its control `test_the_no_filesystem_guard_stops_a_read_of_the_shipped_workflow`
- `test_the_configured_definition_is_among_the_definitions_swept` — criterion 5 — It holds another test's parametrization: shipped_definitions(), used by 364 and 390, must contain the configured definition
- `test_the_reason_reading_finds_a_reason_nested_inside_a_declaration` — criterion 4 — It tests that the module's recorded_reason_keys walk finds a nested reason in a definition the test built
- `test_the_shipped_workflow_declares_only_budgets_that_are_counts` — criterion 2 — test_every_shipped_definition_is_well_formed makes the same check on the same definition and more
- `test_the_shipped_workflow_declares_only_ceilings_that_are_numbers` — criterion 2 — as above
- `test_the_shipped_workflow_routes_every_retry_backwards_to_a_stage_it_defines` — criterion 2 — as above
- `test_this_module_reads_the_shipped_workflow_and_says_so` — criterion 5 — It reads this module's own source (__file__) to check that it calls shipped_workflow(REPO_ROOT and hands the validators only certain argument names, which is how other tests here are written
- `test_two_stages_may_not_share_a_name` — criterion 4 — It tests the builder's refusal of a duplicated stage name

### tests/test_single_story_reader.py

- `test_extract_section_is_gone_from_context_assembler` — criterion 2 — the same test asserts both halves
- `test_story_problems_is_gone_from_the_module` — criterion 2 — tests/test_story_coordinator.py::test_exactly_one_mechanism_reads_a_story_artifact asserts the same and more
- `test_the_single_mechanism_test_was_retargeted_not_removed` — criterion 5 — It reads tests/test_story_coordinator.py and holds the body of test_exactly_one_mechanism_reads_a_story_artifact to three strings, i.e. what another test asserts

### tests/test_stage_baseline.py

- `test_a_forced_edit_and_an_unforced_one_on_a_single_attempt_still_decide` — criterion 2 — The same forced_repair run as 1231 and test_revert_baseline.py:995, asserting a subset (code 0, permitted True)
- `test_a_stage_declaring_the_check_with_no_baseline_still_escalates_naming_it` — criterion 2 — The same run (repair_then_discard_the_baseline on the writing stage, identical target, runner and edit helpers) as test_revert_baseline.py:976, which asserts all of these plus the status and the path in the summary
- `test_no_attempt_number_is_derived_for_the_baseline_anywhere` — criterion 1 — story-037 removed the attempt keying; the behaviour is held by test_the_baseline_path_is_the_declared_name_and_the_stage_and_nothing_else and test_neither_function_takes_an_attempt_argument
- `test_no_prefix_and_neither_declared_name_is_in_the_code` — criterion 2 — Same file, same identical executable_source stripping and same PREFIX/ARTIFACT/BASELINE values as test_revert_baseline.py::test_no_prefix_and_neither_declared_name_is_in_the_code (line 1199), which also checks "clean-clone-result.json", so 1199 fails in every case this does
- `test_nothing_in_run_story_routes_on_the_baseline` — criterion 2 — Code identical to test_revert_baseline.py::test_nothing_in_run_story_routes_on_the_baseline (line 1264)
- `test_reverting_only_the_second_attempts_edit_costs_nothing` — criterion 4 — as above
- `test_reverting_the_stages_whole_edit_to_the_governed_file_fails_the_suite` — criterion 4 — tests the module's scratch_suite helper; the runs built on it fail if it is wrong
- `test_the_baseline_directory_exists_even_when_it_captures_nothing` — criterion 2 — Body identical to test_revert_baseline.py:1083 over the same target fixture and an equivalent capture helper; its docstring says the property "is re-asserted here"
- `test_the_baseline_still_carries_no_schema_and_no_manifest_entry` — criterion 2 — A subset of test_revert_baseline.py::test_the_baseline_carries_no_schema_and_no_manifest_entry (line 1280), which also requires the schema file
- `test_the_capture_names_no_prefix_and_no_baseline_directory` — criterion 2 — A subset of test_revert_baseline.py::test_the_capture_names_no_stage_and_no_prefix (line 1225), same function, stripping and values
- `test_the_check_and_the_clone_builder_are_byte_for_byte_pre_story` — criterion 3 — compares only frozen story-037 copies under tests/history-fixtures/
- `test_the_same_run_with_its_baseline_intact_decides` — criterion 2 — Identical run and assertions to test_revert_baseline.py:995
- `test_this_story_edited_no_schema_no_workflow_and_no_story_artifact` — criterion 4 — Drives conftest.constructed_story/constructed_story_diff over a history it builds - reads nothing shipped (the first sweep removed test_revert_baseline.py:1440, the same shape, as C4)

### tests/test_stage_output_ownership.py

- `test_both_definitions_of_the_era_constant_are_story_007` — criterion 5 — Reads FIRST_SCHEMA_ERA_STORY out of two other test modules (test_story_parser.py, test_schema_directed_parsing.py) and holds both to "story-007"
- `test_every_pre_era_story_still_parses` — criterion 2 — Parses every pre-era story with story_parser.parse and checks the id
- `test_no_committed_story_artifact_was_edited` — criterion 4 — Drives conftest.constructed_story and story_diff through this module's helper over histories it builds
- `test_only_the_implementer_stage_declares_paths_it_may_not_create` — criterion 4 — Checks the module's own built WORKFLOW (materialized by its harness_root fixture) declares may_not_create on the writing stage alone - a fixture-shape check, as its docstring says ("Of the definition these runs execute")
- `test_stories_003_through_006_are_scoped_out_of_corpus_validation` — criterion 5 — Reads test_story_parser.py's era constant and checks story-003/006 fall before it and story-007 does not
- `test_the_declaring_stage_also_declares_the_record_the_check_reads` — criterion 4 — Checks the same built fixture gives the declaring stage a changed_files record
- `test_the_implementer_prompt_injects_the_exceptions` — criterion 4 — Checks "{{stage_exceptions}}" is in the template conftest.materialize_workflow writes (BUILT_PROMPT_FIELDS, conftest.py:1990) - a conftest helper's output, not the shipped prompt

### tests/test_stage_tool_grants.py

- `test_every_fake_runner_in_the_suite_still_satisfies_the_call_site` — criterion 4 — checks the suite's fake runners, which are test helpers; a fake missing a keyword fails every test that drives it — with its control `test_the_fake_runner_scan_reports_one_that_does_not_satisfy_it`
- `test_the_snapshot_reports_a_program_that_does_write` — criterion 4 — It tests the _snapshot helper on a writing stub it builds, not on the shipped guard
- `test_this_modules_config_reader_agrees_with_the_harness_parse` — criterion 4 — It checks this module's allowed_tools_in reader against the harness's own parse

### tests/test_story_mandate.py

- `test_the_mandate_era_corpus_set_has_filled` — criterion 5 — Its docstring states its job: to stop test_every_artifact_of_the_mandate_era_carries_a_mandate (1367) "iterating over nothing and staying green" — a separate premise check for another test

### tests/test_story_parser.py

- `test_the_stories_directory_is_present_and_not_empty` — criterion 5 — Its docstring says it "guards the corpus test below against silently discovering nothing": it is a premise check of test_every_committed_story_parses_and_validates (325)

### tests/test_story_range_endpoint.py

- `test_a_caller_reading_at_an_in_flight_endpoint_reads_the_working_tree` — criterion 4 — It tests conftest.repository_file_at at a None endpoint on a built history
- `test_a_carried_module_whose_story_finished_is_not_still_running` — criterion 4 — It tests story_still_running on built histories
- `test_a_hotfix_after_an_escalated_story_does_not_become_its_endpoint` — criterion 4 — As line 393 after an escalation
- `test_a_hotfix_that_modifies_the_file_is_not_what_the_resolution_returns` — criterion 4 — It tests story_commit_range against a built hotfix
- `test_a_later_storys_completion_is_not_this_storys_endpoint` — criterion 4 — It tests the advance stops at its own story's completion, on a built history
- `test_a_revert_and_restore_after_the_story_does_not_move_the_range` — criterion 4 — It tests story_commit_range against a built revert-and-restore
- `test_a_story_committed_without_escalating_is_untouched_by_the_advance` — criterion 4 — tests conftest.story_commit_range on an ordinary history; every constructed-story control fails if it breaks
- `test_a_story_that_escalated_and_has_not_resumed_has_no_endpoint` — criterion 4 — As line 255, the unresumed case
- `test_a_story_that_escalated_over_its_own_module_is_still_running` — criterion 4 — It tests story_still_running on a built escalating story
- `test_a_story_that_escalated_with_its_file_written_ends_at_its_completion` — criterion 4 — It tests conftest.story_commit_range's endpoint advance on a built escalating history (story-056's subject is a tests/conftest.py helper)
- `test_every_live_baseline_is_still_the_parent_of_the_oldest_add` — criterion 4 — It tests story_commit_range's baseline for every declared reader
- `test_no_completion_subject_shape_is_spelled_a_second_time_in_the_helpers` — criterion 4 — checks the text of conftest's range helpers against the coordinator's subject shape; the helpers are test code
- `test_no_declared_history_reader_ends_at_an_escalation_commit` — criterion 4 — It tests story_commit_range's endpoint for every module in test_baseline_honesty's DECLARED_HISTORY_READERS; its job is that those readers' ranges are not cut short
- `test_no_marker_text_is_spelled_a_second_time_in_the_shared_helpers` — criterion 4 — checks the text of conftest's range helpers against the coordinator's markers; the helpers are test code
- `test_the_committed_question_answers_both_ways` — criterion 4 — It tests head_carries on a built repository
- `test_the_endpoint_advances_past_every_escalation_the_story_made` — criterion 4 — As line 255, two escalations
- `test_the_live_control_module_resolves_exactly_as_it_did` — criterion 4 — As line 468, for test_retry_routing.py
- `test_the_live_escalated_module_ends_at_the_commit_that_finished_its_story` — criterion 4 — It tests conftest.story_commit_range's answer for test_validation_module_naming.py on this repository's merged history (also 3: frozen merged commits)
- `test_the_live_escalated_modules_endpoint_is_no_longer_an_escalation` — criterion 4 — As line 468
- `test_the_pre_story_resolver_is_todays_without_the_advance` — criterion 4 — It tests this module's mutant of tests/conftest.py (a test-helper mutant, not shipped code)
- `test_this_module_names_no_commit_of_this_repositorys_history` — criterion 5 — It reads its own module's source for SHAs; one module, not a scan

### tests/test_suite_run_scope.py

- `test_the_derived_collection_names_the_records_this_story_is_about` — criterion 5 — checks that the parametrization another test rests on collected the records it should; the collection now asserts that where it is derived

### tests/test_suite_turns.py

- `test_neither_retired_key_is_declared_or_set_by_anything_this_repository_ships` — criterion 1 — story-241 removed the two keys; a configuration still setting one is refused, as test_a_configuration_still_setting_a_retired_key_is_refused_at_pre_flight holds
- `test_the_runs_event_vocabulary_declares_no_kind_and_no_field_for_a_wait` — criterion 1 — story-241 removed the wait kind and field

### tests/test_target_root_is_copied_per_test.py (deleted whole: every test in it goes)

- `TestUnderAnotherWorkflowName::test_the_target_is_configured_for_the_overriding_workflow` — criterion 4 — as above
- `test_a_fresh_target_is_clean_under_git_status` — criterion 4 — tests the fixture; a dirty copy fails every run test at pre-flight
- `test_a_mutated_target_leaves_the_template_and_a_later_copy_unchanged` — criterion 4 — It tests that the copy target_root hands out is isolated from its session template
- `test_every_template_in_the_session_names_the_workflow_it_is_keyed_under` — criterion 4 — tests the fixture; modules overriding the workflow fail if it is wrong
- `test_target_root_stays_function_scoped` — criterion 4 — It reads target_root's fixture definition and checks its scope
- `test_the_per_test_path_spawns_no_process` — criterion 4 — tests the fixture's speed only
- `test_the_target_holds_the_tree_the_fixture_wrote` — criterion 4 — tests conftest's target_root fixture; every run test fails without the copy's files
- `test_the_target_is_a_copy_of_the_template_byte_for_byte` — criterion 4 — tests the fixture
- `test_the_target_is_at_the_path_it_always_had` — criterion 4 — tests conftest's target_root fixture
- `test_the_target_stands_on_exactly_one_commit` — criterion 4 — tests the fixture
- `test_the_targets_git_is_a_directory_not_a_pointer` — criterion 4 — It tests conftest's target_root fixture: the copy's .git is a real directory (a worktree cut from the copy is its control)
- `test_the_template_is_never_handed_to_a_test` — criterion 4 — It tests that target_root returns a path under tmp_path that is not the template

### tests/test_terminal_sessions_start_in_the_declared_permission_mode.py

- `test_the_invented_modes_are_none_the_harness_declares` — criterion 4 — It checks this module's invented mode constants

### tests/test_tester_prompt_fixture_guidance.py

- `test_the_control_really_removes_the_guidance_and_nothing_else` — criterion 4 — It checks the cut made by the without_the_guidance helper

### tests/test_the_approval_is_observed.py

- `test_the_added_prose_states_nothing_normative_of_its_own` — criterion 2 — tests/test_planner_injection.py::test_the_planner_template_states_no_required_section_or_field_itself runs the same detector over the whole template
- `test_the_comparison_above_reports_a_strip_of_the_wrong_extent` — criterion 5 — It checks what test_the_strip_removes_the_block_and_leaves_every_other_byte asserts — that its string equality would tell a wrong extent apart — by comparing that test's expected text with a mutation of it
- `test_the_detector_finds_the_sentence_a_rejection_used_to_print` — criterion 1 — Its only job is to back `assert not mentions_the_clean_tree_pre_flight(printed)` (:666) in test_a_rejection_says_where_the_artifacts_are_and_what_removes_them, a line that only guards the sentence story-225 removed from l5-plan's rejection message (a claim that stopped being true, not a rule an agent drifts back toward)
- `test_the_detector_reports_a_normative_spelling_of_the_same_paragraph` — criterion 4 — the control of test_the_added_prose_states_nothing_normative_of_its_own, which goes; it exercises that check on planted input and backs nothing once it goes

### tests/test_the_assist_agent_files_a_brief.py

- `test_the_key_over_each_of_those_is_the_key_it_was` — criterion 2 — test_the_moved_functions_answer_what_they_answered_before asserts the identities themselves are equal, and the key is a pure function of the identity

### tests/test_the_assist_agent_receives_the_brief_schema_and_the_workflows.py

- `test_the_narrowed_launcher_still_renders_the_prose_partial` — criterion 4 — tests a mutant fixture; the tests built on it fail if it is broken

### tests/test_the_decisions_a_run_made_are_read_riskiest_first.py

- `test_the_decisions_are_made_in_an_order_the_report_must_not_keep` — criterion 4 — It checks DECISIONS_MADE, MADE, RISKIEST_FIRST, CROSSING and TIED
- `test_the_uninspected_workflow_declares_a_repair_pass_and_no_inspection` — criterion 4 — It checks the fixture premise of uninspected_workflow()

### tests/test_the_extension_bounds_account_and_walk_agree_with_the_coordinator.py

- `test_no_workflow_prompt_or_schema_changed_and_plan_validation_is_untouched` — in part: only its comparison over its story's own fixed commit range goes (criterion 3: that range's answer cannot change); its check of orchestration/plan_validation.py stays, in this test or another of that module
- `test_the_probe_differs_from_the_fixture_in_the_one_restriction_it_adds` — criterion 4 — It checks PROBE against WORKFLOW
- `test_the_second_verdicts_finding_is_refused_and_names_the_slug` — criterion 4 — It checks the fixture premise of REFUSED_ON_RETURN and REFUSED_AGAIN
- `test_the_two_routed_findings_carry_different_slugs_and_both_are_acted_on` — criterion 4 — It checks the fixture premise of OTHER_ROUTED_FINDING

### tests/test_the_kinds_a_brief_is_filed_under_are_stated_once.py

- `test_the_built_root_declares_the_invented_kinds_and_none_shipped` — criterion 4 — It checks the root that harness_declaring builds and INVENTED_KINDS

### tests/test_the_post_story_inspection_reports_its_other_outcomes.py

- `test_exactly_one_defined_reason_means_the_inspection_produced_no_report` — criterion 4 — It is the premise test for the split between 734 and 758
- `test_the_drop_reasons_are_read_off_the_module_and_are_strings` — criterion 4 — It checks the drop_reason_names() derivation
- `test_the_summary_names_no_drop_reason_constant` — criterion 1 — story-191 removed the hand-written list of drop reasons; the behaviour is held by the summary tests beside it

### tests/test_the_queue_holds_work_and_the_index_holds_receipts.py

- `test_the_harness_configuration_declares_the_keys_it_declared_before` — criterion 3 — reads story-107's own commits
- `test_this_story_left_the_configured_shape_and_the_template_alone` — criterion 3 — compares story-107's own commits

### tests/test_the_resume_guard_asks_about_the_tree_the_harness_is_read_from.py

- `test_no_module_keys_a_mutant_on_the_deleted_condition` — criterion 1 — story-195 removed the condition and the module that keyed a mutant on it
- `test_the_dead_checkout_helper_is_gone` — criterion 1 — story-195 removed _checkout_story_branch
- `test_the_run_works_in_a_worktree_of_the_repository_the_harness_is_read_from` — criterion 4 — It checks the fixture's own shape

### tests/test_the_status_lists_every_story_in_flight_wherever_its_work_lives.py

- `test_the_same_recorder_reports_a_fetch_and_a_program_that_is_not_git` — criterion 4 — It tests the spawned and offenders recorder helpers on commands it builds
- `test_the_same_snapshot_reports_a_written_ref_and_a_taken_lock` — criterion 4 — It tests the snapshot helper on changes it makes itself

### tests/test_turn_ending_instructions.py

- `test_the_sentence_taken_out_of_a_rendering_is_a_sentence` — criterion 4 — Checks the module's helper turn_ending_sentence extracts a whole sentence ("The extraction, checked before anything is compared against it") - a premise-only helper test

### tests/test_undeclared_config_keys.py

- `test_permanent_mentions_holds_fourteen_and_none_is_harness_config` — criterion 5 — It holds another test module's exemption list — tests/test_no_target_stack_in_harness_source.py's PERMANENT_MENTIONS — to a count of fourteen and a membership: checking what another test holds (and pinning a count)
- `test_the_dict_built_fixture_configuration_carries_no_undeclared_key` — criterion 4 — It tests another module's fixture builder, tests/test_config_keys_are_obeyed.py's fixture_config; it names one module, so it is not part of the suite-wide scan beside it
- `test_the_retired_mechanisms_names_appear_nowhere_in_the_repository` — criterion 1 — story-043 removed the retired-key mechanism — with its controls `test_the_scan_that_found_nothing_can_find_something`, `test_the_scan_reaches_this_module`

### tests/test_validation_module_naming.py

- `test_a_call_naming_its_own_repository_is_not_this_rules_business` — criterion 4 — Tests 560's helper unqualified_range_calls on two built strings and conftest.story_commit_range's refusal under tmp_path
- `test_a_call_naming_no_origin_on_a_merged_module_raises` — criterion 4 — Tests conftest._origin_path's refusal, and its message, for a merged module called with no origin
- `test_a_merged_module_declares_two_origins` — criterion 4 — tests a conftest table; test_a_call_naming_no_origin_on_a_merged_module_raises fails if a merged module has one origin
- `test_a_module_with_no_declaration_resolves_its_own_path` — criterion 4 — Drives conftest.story_commit_range and story_diff over a history the test builds
- `test_a_renamed_modules_differential_assertion_still_goes_red` — criterion 4 — Drives conftest.story_diff, with the real STORY_ORIGINS mapping, over histories the test builds
- `test_an_origin_a_module_does_not_declare_is_refused` — criterion 4 — Tests conftest._origin_path's refusal of an origin the module does not declare (conftest.py:296-312)
- `test_both_artifacts_this_file_uses_are_what_they_claim_to_be` — criterion 4 — Checks this module's fixture constants OFFENDING_ARTIFACT and WELL_NAMED_ARTIFACT pass read_story and the other plan checks - a premise-only test of fixtures
- `test_dropping_the_origin_is_a_refusal_rather_than_a_wrong_answer` — criterion 4 — tests conftest.story_diff's refusal when no origin is declared
- `test_each_declared_origin_resolves_a_different_story` — criterion 4 — tests a conftest table against fixed history; no other test depends on it
- `test_every_declared_origin_has_a_revision_carrying_no_blob` — criterion 5 — Its stated job is to make the guard inside tests/test_contract_assertions_bite.py's story_011_before_this_story "necessary rather than decorative": it calls conftest.repository_file_at at the newest revision of each STORY_ORIGINS path on this repository's frozen history
- `test_every_story_range_call_in_a_merged_module_names_its_origin` — criterion 5 — Reads the source of two named test modules (test_planner_injection.py, test_clean_clone_check.py) for unqualified story-range calls - not a scan, and it finds none, so it appends a probe to have anything to count
- `test_no_committed_story_artifact_was_rewritten` — criterion 3 — compares story-038's own commits — with its controls `test_the_same_comparison_reports_a_record_the_story_did_rewrite`, `test_this_modules_own_resolution_is_the_undeclared_one`
- `test_no_file_under_the_runs_archive_was_rewritten` — criterion 3 — compares story-038's own commits
- `test_no_module_under_tests_is_named_for_a_story_number` — criterion 2 — matches the same pattern over the same directory as tests/test_baseline_honesty.py::test_no_module_under_tests_is_named_for_a_story_number — with its control `test_the_same_search_reports_planted_violations`
- `test_the_control_for_every_incomplete_story_above_is_the_complete_one` — criterion 5 — Its only job is to show 704's four cases have something to check (naming_problems can report)
- `test_the_guard_did_not_turn_the_refusal_into_a_pass` — criterion 5 — Drives tests/test_contract_assertions_bite.py's resolution_against fixture and synthetic_history helper - another test module's resolution, whose own refusal test stays there
- `test_the_prompt_check_is_not_satisfied_by_any_paragraph` — criterion 3 — Both assertions are over string literals the test defines (an unrelated sentence lacks "name a validation module"; a sentence written with "test_story_" contains it) and it never calls 879's check, so nothing can make it fail
- `test_the_recorded_ranges_come_from_the_declaration_and_not_from_the_name` — criterion 4 — tests conftest's STORY_ORIGINS table against fixed history; test_the_six_recorded_ranges_resolve_after_the_rename fails if an origin is wrong
- `test_the_renamed_modules_all_exist_under_their_new_names` — criterion 4 — Checks the tests/conftest.py constant STORY_ORIGINS: every key names a present module, 32 keys, 34 origins
- `test_the_same_assertion_passes_when_its_subject_is_respected` — criterion 4 — The respected half of 426: the same helper on built histories
- `test_the_same_walk_without_the_guard_raises_on_this_history` — criterion 4 — tests conftest.repository_file_at's refusal on this repository's history
- `test_the_scan_reports_the_same_module_with_the_qualification_removed` — criterion 5 — Planted control of 560's check, which reads only two named test modules; it goes with its check
- `test_the_search_does_not_read_the_archive_paths_as_tests_paths` — criterion 4 — Tests the helper paths_under_tests_named_in on two built strings
- `test_the_six_recorded_ranges_resolve_after_the_rename` — criterion 4 — Checks conftest.story_commit_range resolves six renamed modules to recorded shas on this repository's history
- `test_the_standing_scan_is_in_the_suite_and_runs_over_the_directory` — criterion 2 — calls honesty's own story_numbered_modules over the directory tests/test_baseline_honesty.py::test_no_module_under_tests_is_named_for_a_story_number reads — with its control `test_the_standing_scan_reports_a_violation_planted_in_a_directory`
- `test_the_story_011_baseline_resolves_past_the_rename_commit` — criterion 5 — runs tests/test_contract_assertions_bite.py's story_011_before_this_story walk to check it
- `test_the_two_modules_named_for_a_story_subject_are_untouched` — criterion 4 — Checks this module's STORY_NUMBERED constant skips two named test modules and that those two test files exist
- `test_without_the_declaration_the_same_violation_goes_vacuously_green` — criterion 4 — Shows conftest.story_commit_range resolves an undeclared renamed module to its rename commit on a built history - a property of the helper and its mapping

### tests/test_what_became_of_a_finding_is_true_on_every_path.py

- `test_no_shipped_text_says_a_decline_changes_nothing_about_what_is_filed` — criterion 1 — story-228 removed the three sentences; none came back — with its control `test_the_reading_reports_each_superseded_sentence_planted_back`
- `test_the_history_schemas_the_contracts_and_the_stage_prompts_are_untouched` — criterion 3 — compares story-228's own two commits — with its control `test_the_same_comparison_tells_an_edited_path_apart`

### tests/test_what_the_inspector_files_is_not_noise.py

- `test_every_inspection_in_this_module_is_driven_through_a_fake_runner` — criterion 5 — It reads its own source for agent_runner
- `test_the_findings_this_module_writes_conform_to_the_shipped_shape` — criterion 4 — tests the module's finding helpers; a finding that did not conform would be dropped and fail the tests that file it

### tests/test_which_tests_are_not_needed_is_the_standards_to_say.py

- `test_the_criteria_read_from_the_standard_are_each_of_its_criteria` — criterion 4 — It checks this module's criteria_items reader against the shipped standard
- `test_the_prompts_read_here_cover_every_kind_of_stage_that_writes_or_judges` — criterion 4 — It is the premise test for the PROMPTS, VALIDATING and CODE_OWNING parametrizations (e.g. :680, :802)

### tests/test_workflow_proposal.py

- `test_the_builder_defaults_the_statement_and_takes_none_to_omit_it` — criterion 4 — It tests conftest.build_workflow's applies_when default and its None-omits branch ("The fixture half of the same fact")
- `test_the_definitions_this_module_builds_can_be_told_apart` — criterion 4 — It asserts the module's three built definitions ADDING, PRESERVING and THIRD differ in name, applies_when, prefix and stages — constants under tests/
- `test_the_stub_writes_only_where_the_real_turn_could_have_written` — criterion 4 — It drives the module's stub `claude` (stub_source) directly to show it writes inside its cwd and nowhere else — a test of a test helper

### tests/test_workflow_selection.py

- `test_no_committed_story_artifact_is_edited_by_a_story_like_this_one` — criterion 4 — restated over a story the test builds
- `test_the_paths_this_story_declares_out_of_scope_are_left_alone` — criterion 4 — as above
- `test_the_two_definitions_this_module_builds_can_be_told_apart` — criterion 4 — It asserts the module's two built definitions SELECTED and CONFIGURED differ in name, distinctive stages and restricted prefixes — constants under tests/

## Premise checks moved to their point of use

Each entry: the module, the place the check goes, the property it asserts, the kept tests it protects, and the removed tests it replaces.

- In tests/test_baseline_honesty.py: scanned_modules() (:331) — the list it returns is non-empty (the suite's modules less the one exempt) — protects test_no_module_in_the_suite_resolves_a_dishonest_baseline (365) — replaces test_the_scan_discovers_modules_and_finds_some (348), test_shared_baseline_resolution.py::test_exactly_one_module_is_exempt_and_the_exemption_is_stated (1131), test_shared_baseline_resolution.py::test_the_scanned_set_is_discovered_by_globbing_and_cannot_be_empty (1161).
- In tests/test_baseline_honesty.py: all_modules() (:338) — the list it returns is non-empty — protects test_no_module_runs_git_without_saying_where (374), test_no_module_under_tests_mutates_a_pinned_revision (1225), test_no_module_under_tests_asserts_the_phrase_it_planted (4627), test_no_test_reads_the_harness_records_this_repository_tracks.py::test_the_modules_reaching_a_tracked_record_directory_are_exactly_the_declared_ones (251) (the last through reading_modules; 1902, 3026 and 3901 already assert it in their own bodies at :1910, :3054, :3927) — replaces test_this_rule_names_no_exempt_module_and_says_why (1236), test_the_glob_this_rule_runs_over_found_modules (4643).
- In tests/test_baseline_honesty.py: constructing_modules() (:609) — the list it returns is non-empty — protects test_no_module_under_tests_builds_a_module_at_runtime (615) — replaces test_exactly_one_module_may_build_one_and_it_holds_the_shared_loaders (625).
- In tests/test_baseline_honesty.py: reading_modules() (:855) — the list it returns is non-empty — protects test_no_module_under_tests_reads_a_repository_file_out_of_git (860) — replaces test_exactly_one_module_may_read_one_and_it_holds_the_shared_reader (870).
- In tests/test_baseline_honesty.py: test_the_modules_reading_a_live_artifact_are_exactly_the_declared_ones (3026), in its own body — DECLARED_LIVE_ARTIFACT_READERS is written out in this module as a literal mapping of module names, not computed from what the scan reports (a derived list would equal the scan by construction) — protects test_the_modules_reading_a_live_artifact_are_exactly_the_declared_ones (3026) — replaces test_the_declared_list_is_a_list_and_not_a_derivation (3256).
- In tests/test_baseline_honesty.py: test_the_modules_resolving_this_repositorys_history_are_exactly_declared (3901), in its own body — DECLARED_HISTORY_READERS is written out as a literal mapping, not computed from the scan — protects test_the_modules_resolving_this_repositorys_history_are_exactly_declared (3901) — replaces test_the_declared_history_list_is_a_list_and_not_a_derivation (4219).
- In tests/test_baseline_honesty.py: without_the_commit_graph_guidance (:4314) — the cut text is shorter than the rendering yet still carries its opening and closing text, including the fixture guidance just above the cut — protects test_every_phrase_this_section_looks_for_is_absent_once_it_is_removed (4372) — replaces test_the_control_removes_the_commit_graph_guidance_and_nothing_else (4351).
- In tests/test_planner_injection.py: beside WORKFLOW (:106-134), at import (or inside stage_names()/declared_restrictions(), :550-563) — the built workflow yields at least one stage name and at least one path restriction, with restrictions of both senses (a create restriction and a confinement) — protects test_the_template_names_no_workflow_stage_of_its_own (689), test_the_template_names_no_restricted_prefix_of_its_own (695), test_the_rendered_prompt_names_every_stage_the_workflow_defines (823), test_the_rendered_prompt_states_every_declared_create_restriction (827), test_the_workflow_fact_coverage_comes_from_the_injection_not_leftover_prose (859) — replaces test_the_workflow_defines_the_four_expected_stages (649) (its built half; the deployed half is already asserted at :1042).
- In tests/test_planner_injection.py: rules() (:546) — the shipped rules declare at least one blocked path — protects test_the_rendered_prompt_lists_every_blocked_path_as_repository_wide (831), test_l5_plan_injects_the_workflow_facts_into_the_session_prompt (1004) (933 already asserts it at :963) — replaces test_the_workflow_defines_the_four_expected_stages (649).
- In tests/test_validation_module_naming.py: test_a_half_it_cannot_see_yields_no_problem_and_raises_nothing (704), in its own body — the same check reports a problem for the complete story (a file entry naming a story-numbered module), so the four empty answers are not a check that answers nothing — protects test_a_half_it_cannot_see_yields_no_problem_and_raises_nothing (704) — replaces test_the_control_for_every_incomplete_story_above_is_the_complete_one (708).
- In tests/test_no_test_reads_the_harness_records_this_repository_tracks.py: TRACKED_RECORD_DIRECTORIES (:84), where it is built — non-empty — protects test_the_modules_reaching_a_tracked_record_directory_are_exactly_the_declared_ones (251), test_the_scan_reports_each_route_to_a_tracked_record_directory (324) — replaces test_the_scan_has_a_tracked_record_directory_to_look_for (241).
- In tests/test_a_run_stands_on_its_branch_first.py: escalated_and_fixed (:450) — the repository it returns stands on the default branch, with cross-run history files committed on the story branch and none of them carried by the default branch — protects test_a_resume_from_another_branch_reaches_its_stage (500), test_a_resume_from_the_story_branch_is_unchanged (531) (568 asserts it in its own body, :584-588) — replaces test_the_history_the_branches_disagree_about_is_what_git_refuses_over (468).
- In tests/test_turn_ending_instructions.py: turn_ending_sentence (:145) — what it extracts is a whole sentence: it ends at the colon, runs to several words, and holds no placeholder and not the run directory itself — protects test_every_stage_that_writes_to_the_run_directory_carries_the_sentence (201), test_the_sentence_stands_in_the_same_place_in_every_rendering (211), test_no_rendering_states_the_rule_more_than_once (222), test_the_placement_check_reports_a_rendering_without_the_sentence (230), test_that_scan_reports_a_rendering_with_the_passage_cut_out (491) — replaces test_the_sentence_taken_out_of_a_rendering_is_a_sentence (167).
- In tests/test_contract_assertions_bite.py: control_repo (:229), the session fixture, which 250 then requests — when built, the contract tests the violations name pass in the unmutated copy (exit 0, something passed, not "no tests ran"), so each case's red is the mutation's — protects test_the_contract_fails_when_the_shape_it_names_is_violated (250) — replaces test_the_contract_file_passes_against_an_unmutated_coordinator (234).
- In tests/test_config_keys_are_obeyed.py: harness_copy_template (:3487), the session fixture — before it returns, every proof node passes in a copy of the template (the template itself stays unrun), so a key's red under mutation is the mutation's — protects test_the_proof_for_each_key_goes_red_when_that_key_stops_being_read (3549) — replaces test_the_pristine_copy_runs_every_proof_green (3534).
- In tests/test_config_keys_are_obeyed.py: test_removing_the_new_schemas_manifest_line_turns_the_inventory_red (3603), in its own body — the inventory nodes pass in the copy before the manifest line is removed — protects test_removing_the_new_schemas_manifest_line_turns_the_inventory_red (3603) — replaces test_the_inventory_agrees_in_both_directions_with_the_new_schema_present (3597).
- In tests/test_config_keys_are_obeyed.py: the parametrization of test_the_proof_for_each_key_goes_red_when_that_key_stops_being_read (:3548) — it runs over every key the schema declares (DECLARED) rather than over KEY_PROOFS, so a declared key with no proof or no mutation fails as a missing entry instead of dropping out — protects test_the_proof_for_each_key_goes_red_when_that_key_stops_being_read (3549) — replaces test_every_declared_key_has_a_proof_and_every_proof_names_a_declared_key (1485).
- In tests/test_config_keys_are_obeyed.py: sources_to_scan (:1608) — the list includes the extensionless entry points under scripts/ as well as the orchestration modules — protects test_the_keys_the_harness_reads_and_the_keys_the_schema_declares_are_equal (1643), test_terminal_sessions_start_in_the_declared_permission_mode.py::test_the_key_is_read_in_one_module_under_orchestration_and_in_no_script (644), test_a_target_declares_the_kinds_its_briefs_are_filed_under.py::test_one_function_reads_a_vocabularys_entries (471) (the second's "in no script" half and the third's scripts half are what an empty scripts listing would empty; test_execution_history.py asserts it in its own body at :880) — replaces test_the_scan_reads_the_scripts_that_carry_no_py_suffix (1628).
- In tests/test_config_keys_are_obeyed.py: fixture_config (:1108), checked over VARYING before the overrides are applied — no varying value equals the value this repository's own configuration sets for that key (a value equal to the fallback is already caught where used: 3549 requires "1 failed", :3570; the token convention itself needs no move) — protects every KEY_PROOFS proof that builds its target's configuration from fixture_config — replaces test_no_proof_value_is_a_default_or_this_repositorys_own_configured_value (1753), test_every_varying_value_carries_the_distinctive_token (1758) (the first's own-value half; that test's move was missing from premise-actions).
- In tests/test_coordinator_contract.py: required_artifacts (:126) — the set it returns holds at least one stage output beyond the coordinator's own four artifacts — protects test_a_completed_run_produces_the_artifacts_it_must (894) — replaces test_the_required_artifacts_are_derived_from_the_workflow_definition (899).
- In tests/test_coordinator_runs_the_suite.py: test_the_declared_suite_run_executes_the_configured_command (526), in its own body — the probe name SUITE_ARTIFACT occurs nowhere in the coordinator's source, so finding the record under it means the name came off the declaration — protects test_the_declared_suite_run_executes_the_configured_command (526) — replaces test_the_declared_artifact_name_is_one_the_harness_does_not_carry (242).
- In tests/test_coordinator_runs_the_suite.py: COORDINATOR_RECORD_SCHEMAS (:1203), where it is derived — non-empty, and one distinct shipped schema per declaration key (as many as SUITE_DECLARATION_KEYS) — protects test_every_coordinator_suite_record_declares_the_output_path (1247), test_suite_run_scope.py::test_a_run_of_the_configured_command_records_an_empty_scope (506), test_suite_run_scope.py::test_the_shipped_nomination_sub_schema_declares_no_scope_either (624), test_suite_run_scope.py::test_the_census_record_and_its_schema_carry_no_scope (639) (the last three through RECORD_SCHEMAS, zipped from it at test_suite_run_scope.py:389) — replaces test_the_derived_collection_names_the_three_shipped_records (1208).
- In tests/test_coordinator_runs_the_suite.py: ORCHESTRATION_MODULES (:1360), where it is built — non-empty and includes story_coordinator.py — protects test_no_orchestration_module_derives_a_count_from_a_suites_output (1384) — replaces test_the_scan_has_modules_to_scan (1375).
- In tests/test_a_red_suite_is_described_where_it_lands.py: the held (:455) and shipped (:460) fixtures, beside definitions' existing refusal of an empty listing (:448) — held holds at least one judging role and at least one authoring role; shipped's texts are all non-empty and more than one of them carries a self-route slot — protects test_no_shipped_prompt_says_a_red_suite_returns_that_stage_to_itself (490), test_every_shipped_judging_prompt_says_what_a_non_zero_suite_exit_means (496), test_every_shipped_authoring_prompt_says_what_follows_a_red_suite (502), test_the_shipped_self_route_slots_agree_with_one_another (509) — replaces test_the_shipped_arrangement_is_worth_checking (464), test_a_workflow_declaring_no_suite_run_puts_its_judge_outside_the_rule (853), test_a_stage_that_stops_declaring_the_suite_run_stops_being_held (1006) (the last two only for their "is held" halves).
- In tests/test_retained_suite_runs.py: ORCHESTRATION_MODULES (:109), where it is built — non-empty and includes story_coordinator.py — protects test_no_orchestration_module_spells_a_retained_or_canonical_name (600) — replaces test_the_scan_has_modules_to_scan (591).
- In tests/test_clean_clone_check.py: test_the_same_source_fails_under_the_previous_command (1996), in its own body — its failure comes from the planted entry: with the entry removed, the same old-command module clones the same source — protects test_the_same_source_fails_under_the_previous_command (1996), test_a_source_a_directory_copy_cannot_read_still_clones (1982) (the second through the first: a fixture that was never hostile makes "the clone succeeds" say nothing) — replaces test_the_previous_command_clones_the_same_repository_without_that_entry (2013).
- In tests/test_shipped_workflow_is_valid.py: shipped_definitions() (:343), which runs at collection — the mapping includes the configured definition, so it is never empty — protects test_every_shipped_definition_is_well_formed (364), test_every_shipped_definition_names_prompts_and_schemas_that_exist (390), test_every_shipped_definition_declares_a_repair_pass_it_can_take (1333), test_every_shipped_definition_inspects_before_the_stage_that_judges (1400), test_every_shipped_definition_passes_the_inspection_declaration_check (1423), test_the_shipped_inspection_declarations_name_one_artifact_between_them (1445) — replaces test_the_configured_definition_is_among_the_definitions_swept (349).
- In tests/test_shipped_workflow_is_valid.py: the parametrization of test_that_reading_reports_a_ceiling_whose_reason_does_not_state_it (765) — workflow-level (run ceiling) cases beside the stage-level ones, so the reading is shown to report a run ceiling whose reason does not state it — protects test_every_ceiling_this_deployment_declares_is_recorded_that_way_too (782) (the shipped definitions declare a run ceiling, and nothing else shows the reading can report one) — replaces test_a_declared_ceiling_is_recorded_where_a_reader_meets_the_number (735).
- In tests/test_story_parser.py: committed_stories() (:282) — returns at least one committed artifact — protects test_every_committed_story_parses_and_validates (325) — replaces test_the_stories_directory_is_present_and_not_empty (286).
- In tests/test_self_routing_retry.py: BUDGETLESS_CASES (:752), at import — every mechanical failure class has at least one budgetless case, which also means the list is never empty — protects test_a_stage_declaring_no_budget_escalates_on_every_mechanical_failure (769) — replaces test_every_mechanical_failure_is_reachable_at_some_budgetless_stage (761), test_the_workflow_this_file_reads_still_has_something_to_say (227) (the second's other premises already fail loudly at import: BUDGETED_DECLARATIONS[0] at :172 and the next() calls at :176-184).
- In tests/test_self_routing_retry.py: DEEP_BUDGETS (:949), at import — non-empty — protects test_every_failure_within_the_budget_re_runs_the_stage_in_place (967), test_one_failure_past_a_budget_above_one_escalates_naming_that_budget (993) — replaces test_some_stage_declares_room_for_more_than_one_self_route (954).
- In tests/test_harness_layer_extraction.py: test_assist_receives_the_prose_partial_and_not_the_harness_one (475), in its own body beside :494 — the harness partial (prompts/harness-layer.md) itself carries "[Harness Layer]" and "All work must:", the two strings asserted absent from the assist template (the placeholder half is already asserted at :494-495) — protects test_assist_receives_the_prose_partial_and_not_the_harness_one (475) — replaces test_a_question_to_the_developer_is_about_consequences.py::test_the_same_searches_find_the_harness_layer_where_it_is_injected (625).
- In tests/test_documented_claim_support.py: test_an_added_claim_about_a_story_with_no_merged_work_is_reported (599), in its own body before its every-line loop — ADDED_CLAIM is a paragraph of more than one line, carrying the asides its docstring names — protects test_an_added_claim_about_a_story_with_no_merged_work_is_reported (599) — replaces test_this_module_holds_exactly_one_test_of_the_report_a_claim_behaviour (1959) (its prose half; the exactly-one half guards nothing that could pass vacuously).
- In tests/test_correction_pass.py: beside DECLARED_ENTRY and DIVERTED_CATEGORIES (:158-165), at import — the declared entry is not the verifying stage, and more than one declared category routes somewhere other than the declared entry — protects test_the_declared_stage_runs_again_within_the_same_run (510), test_every_declared_category_enters_at_the_declared_stage (855), test_no_stage_before_the_declared_entry_is_invoked_by_a_pass (875), test_a_workflow_naming_a_different_stage_enters_at_that_stage (890) — replaces test_declared_categories_route_somewhere_other_than_the_declared_entry (489), test_the_declared_entry_is_a_stage_the_fixture_defines (481) (the second's "not the verifier" half; its move was missing from premise-actions).
- In tests/test_repair_pass.py: beside REPAIR and BUDGET (:165-167), at import — the repair declaration names no stage of its own and its budget is more than one — protects test_the_budget_comes_off_the_declaration_too (1579) — replaces test_the_declaration_names_no_entry_stage_of_its_own (610).
- In tests/test_filed_query.py: PROJECT_SUBCOMMANDS (:2675), where it is built — it finds at least one project subcommand in the shipped template — protects test_every_failure_after_the_issue_exists_is_transient (2863) — replaces test_a_failed_board_read_is_tried_again.py::test_the_sweep_of_board_calls_still_finds_every_subcommand (625), test_the_template_declares_the_constants_the_board_tests_override (2803) (the second's move was missing from premise-actions; its prefix half is isolation, not a premise, and its GRAPHQL_INVOCATIONS half is already loud because each case requires the call it fails to have been made).
- In tests/test_filed_query.py: the_kill_landed_before_the_child_could_write (:1099), before it decides — the spawn bound is shorter than the child's sleep, which is shorter than the leader's sleep — protects test_the_kill_reaches_the_children_the_command_spawned (1128) — replaces test_the_bounds_the_process_group_tests_rest_on_are_ordered (505).
- In tests/test_filed_query.py: axis() (:383) — each axis resolves to at least two non-empty string values, so a filing writing one of them is a choice — protects test_an_item_whose_field_values_were_not_obtained_is_a_failure_to_know (2990), test_a_filed_brief_carries_its_classification_on_the_board (3428), test_a_field_the_project_does_not_have_costs_that_field_alone (3490), test_a_field_whose_options_lack_the_value_costs_that_field_alone (3522) — replaces test_every_axis_the_classification_is_written_over_carries_values (2824).
- In tests/test_filed_query.py: beside ROUTED (:4051), at import — every case can tell the rule apart: the deferred and reviewed categories exist and differ; the overriding-prefix list is non-empty, the overriding path starts with one of its prefixes and the near-miss and ordinary paths start with none; the review and deferred columns differ from each other and from the default status option and are offered by the board; the table expects both columns — protects test_a_filed_brief_lands_in_the_column_its_classification_decides (4125) — replaces test_the_routing_cases_are_drawn_from_what_the_installed_copy_declares (4088).
- In tests/test_workflow_selection.py: beside SELECTED and CONFIGURED (:171-177), at import — the two names differ, each definition declares a stage the other lacks, and each declares a create restriction the other does not share — protects test_a_run_executes_the_workflow_its_story_artifact_names (596), test_a_run_whose_artifact_names_no_workflow_executes_the_configured_one (613), test_the_prompt_each_stage_received_carries_the_named_workflows_stages (636), test_a_resumed_run_loads_the_workflow_its_state_recorded (795), test_a_start_stage_is_checked_against_the_selected_workflow (953), test_a_stage_exception_is_checked_against_the_selected_workflow (973), test_l5_plan_renders_the_planner_against_the_workflow_the_argument_names (1189) — replaces test_the_two_definitions_this_module_builds_can_be_told_apart (202).
- In tests/test_workflow_proposal.py: beside ADDING, PRESERVING and THIRD (:184-196), at import — the three have different names, different applies_when statements and different restricted prefixes, and each declares a stage each of the others lacks — protects test_pressing_enter_plans_under_the_proposal (1256), test_naming_another_workflow_plans_under_the_one_the_developer_typed (1265), test_a_third_definition_can_be_proposed_and_confirmed_with_no_prompt_edit (1412) and every other rendered_against case here (thirteen in all), plus the importers that render against ADDING (e.g. test_config_keys_are_obeyed.py:96) — replaces test_the_definitions_this_module_builds_can_be_told_apart (212).
- In tests/test_story_mandate.py: test_every_artifact_of_the_mandate_era_carries_a_mandate (1367), in its own body before its loop — at least one committed artifact falls in the mandate era — protects test_every_artifact_of_the_mandate_era_carries_a_mandate (1367) — replaces test_the_mandate_era_corpus_set_has_filled (1347).
- In tests/test_retry_routing.py: beside DESTINATIONS (:135), at import — the categories route to different stages — protects test_a_failed_verification_routes_to_the_stage_its_category_names (477), test_retry_history_records_the_destination_the_run_actually_took (544), test_a_coordinator_that_routes_to_a_constant_is_caught (520) (520's next() at :529 already refuses the case where every category routes to the first stage) — replaces test_the_two_categories_do_not_route_to_the_same_stage (499).
- In tests/test_a_stage_declares_how_hard_its_agent_thinks.py: shipped_definitions() (:1043), which runs at collection — the mapping includes the configured workflow, so it is never empty — protects test_every_level_a_shipped_definition_declares_states_itself_in_its_reason (1059), test_every_shipped_stage_and_inspection_declares_a_level (1070) — replaces test_the_definition_this_repository_configures_is_among_those_swept (1049).
- In tests/test_a_stage_records_every_file_it_touched.py: beside RECORD and OTHER_RECORD (:107-108), at import (COORDINATOR_SOURCE is read at :96) — neither probe name occurs in the coordinator's source — protects test_a_stage_that_omits_a_file_it_wrote_is_re_entered_on_the_new_cause (588), test_an_exhausted_bookkeeping_budget_escalates_naming_what_was_omitted (768), test_a_path_another_stages_record_accounts_for_is_not_reported_here (990) — replaces test_the_record_names_this_module_declares_are_names_the_harness_lacks (235).
- In tests/test_bookkeeping_self_route_budget.py: the parametrization of the three pair tests (:507, :547, :582) — they run over the coordinator's own bookkeeping causes (BOOKKEEPING_SELF_ROUTE_FAILURES) and look each sequence up, so a cause classified as bookkeeping with no sequence fails instead of dropping out — protects test_a_bookkeeping_re_entry_leaves_the_failure_budget_whole (508), test_the_same_sequence_under_an_unsplit_budget_stops_one_failure_early (548), test_the_split_run_reached_a_failure_the_unsplit_one_never_saw (583) — replaces test_every_bookkeeping_cause_is_driven_to_a_failure (498).
- In tests/test_a_stage_cannot_edit_its_own_story.py: beside RECORDING_STAGES (:98), at import — it holds more than one stage — protects test_a_stage_naming_a_path_beneath_the_stories_directory_escalates (228), test_the_same_record_without_the_stories_prefix_completes_the_run (259) — replaces test_the_covered_stages_are_the_workflow_stages_that_declare_a_record (298).
- In tests/test_an_unapproved_plan_is_approved_when_its_story_is_run.py: screened() (:404) — UNSHOWN is non-empty (the shipped opening bound leaves at least one paragraph off the screen) and the artifact it returns carries every paragraph and gap — protects test_the_plan_is_shown_with_where_it_will_go_before_the_question (430) (its loop over UNSHOWN at :455 passes on an empty tuple) — replaces test_the_screened_artifact_carries_more_opening_than_is_shown (413).
- In tests/test_archived_check_results.py: beside the check artifact names (:143-155), at import (COORDINATOR_SOURCE is read at :84) — none of the six probe names occurs in the coordinator's source — protects test_the_archive_holds_every_check_result_attempt_1_produced (451), test_the_archive_holds_exactly_what_attempt_1_produced (461), test_a_check_declaration_the_repository_does_not_ship_archives_itself (608) — replaces test_every_declared_check_name_is_one_the_harness_does_not_carry (235).
- In tests/test_inspection_findings_reach_the_story.py: beside CORRECTION_ENTRY (:228), at import — the correction pass re-enters at a stage the workflow defines that is not the judging stage — protects test_a_correction_pass_reentering_the_judge_makes_no_second_invocation (1546) — replaces test_the_correction_pass_reenters_somewhere_other_than_the_judging_stage (760).
- In tests/test_inspection_findings_reach_the_story.py: shipped_judging_prompts() (:2922), which runs at collection — returns at least one prompt — protects test_the_judging_prompt_asks_for_the_slug_and_says_what_an_unnamed_one_becomes (2946) — replaces test_a_shipped_workflow_declares_the_inspection_on_a_prompted_stage (2935).
- In tests/test_pass_grants_expire_with_the_pass.py: beside SEALED_DIRECTORY and RESTRICTED_DIRECTORY (:516-525), at import — without the slash rule the scope-extension check refuses each of them: the sealed prefix on the blocked-path bound, the restricted directory on the writing stage's confinement — protects test_a_slash_terminated_path_under_the_blocked_prefix_escalates_rather_than_refusing (555), test_a_slash_terminated_path_the_restriction_governs_escalates_rather_than_refusing (570) (whose "no refusal event" would otherwise hold for findings no bound takes) — replaces test_the_directory_shaped_findings_are_ones_a_bound_would_refuse (528).
- In tests/test_pass_grants_expire_with_the_pass.py: beside SEALED_PLAIN and UNSEALED_PLAIN (:1034-1038), at import — neither carries the extension field — protects test_the_check_refuses_a_blocked_path_with_or_without_an_extension (1049), test_a_blocked_path_without_an_extension_is_refused_before_the_pass_routes (1065), test_a_blocked_path_without_an_extension_is_declined_with_the_bound_as_its_reason (1113) — replaces test_the_plain_findings_carry_no_extension_and_one_is_blocked (1041).
- In tests/test_the_status_lists_every_story_in_flight_wherever_its_work_lives.py: snapshot() (:863) — it refuses to return an empty capture — protects test_the_status_writes_nothing_fetches_nothing_and_spawns_nothing_but_git (942), test_the_shipped_command_writes_nothing (965) and its importers' comparisons at test_a_story_is_found_by_its_brief.py:636-644 and test_the_status_says_waiting_only_where_running_the_story_offers_the_plan.py:555-564 — replaces test_the_same_snapshot_reports_a_written_ref_and_a_taken_lock (981).
- In tests/test_a_completed_run_says_what_became_of_its_findings.py: after HISTORY_SCHEMA is loaded (:284), at import — VERIFICATION_PASSED (:199) is a kind the execution-history enum declares — protects test_a_verdict_meeting_both_spent_allowances_accounts_for_both (1242) (through both_allowances_met_on_one_verdict's absence at :1237-1238) — replaces test_the_event_kinds_this_module_looks_for_are_kinds_the_history_declares (341).
- In tests/test_a_finding_missing_only_its_workflow_is_filed.py: beside CONFIGURED and NAMED_BY_THE_FINDING (:167-168), at import — the two names differ — protects test_a_finding_complete_but_for_its_workflow_is_filed_under_the_configured_one (255), test_the_supplied_brief_says_in_its_body_that_the_workflow_was_supplied (278), test_a_finding_that_named_its_workflow_comes_back_from_the_supply_untouched (459), test_the_supply_leaves_what_the_invocation_wrote_as_it_wrote_it (478) — replaces test_the_fixture_names_two_different_workflows_the_harness_defines (202).
- In tests/test_a_targets_configured_values_are_read_not_written.py: beside INVENTED (:414), at import — it gives a value for every board constant, each non-empty and different from the value this target declares — protects test_a_copy_declaring_an_invented_board_files_onto_that_one (553) — replaces test_the_invented_board_shares_nothing_with_the_one_this_target_declares (428).
- In tests/test_a_targets_configured_values_are_read_not_written.py: beside COVERED (:162), at import — it holds the deriving module and more than one module importing its values (which also means BOARD_VALUE_NAMES is non-empty; the values' own non-emptiness stays with 370) — protects test_no_covered_module_writes_a_board_value_down (250), test_the_same_scan_reports_a_binding_planted_in_that_module (268), test_an_importing_module_binds_no_board_value_of_its_own (349) — replaces test_the_discovery_finds_the_deriving_module_and_the_modules_importing_it (165).
- In tests/test_a_test_copying_a_declared_value_fails_verification.py: beside WORKFLOWS (:287), at import (not inside shipped_judging(), which an empty parametrization never calls) — there is at least one shipped workflow, and shipped_judging reads a distinct judging prompt for each — protects test_the_statement_reads_every_test_and_fails_a_copy_the_run_brought_in (560), test_the_routing_table_names_the_case_where_the_prompt_routes_a_copy (705) and the seven other tests parametrized over WORKFLOWS (:571-733) — replaces test_the_prompts_read_here_are_the_shipped_verifier_prompts (313).
- In tests/test_stage_tool_grants.py: test_no_granted_entry_names_a_command_that_writes (1014), in its own body — for the shipped config, the list judged is the whole configured list (judge harness_config.load_config's own parse, or require the module's reader to agree with it before judging) — protects test_no_granted_entry_names_a_command_that_writes (1014) — replaces test_this_modules_config_reader_agrees_with_the_harness_parse (941).
- In tests/test_stage_tool_grants.py: _snapshot (:483) — it refuses to return an empty capture — protects test_the_guard_writes_nothing_to_the_payload_it_was_given (490) — replaces test_the_snapshot_reports_a_program_that_does_write (507).
- In tests/test_terminal_sessions_start_in_the_declared_permission_mode.py: beside A_NAMED_MODE and LISTED_MODES (:153-158), at import — the invented modes differ from the harness default, from the mode l5-plan declares for its classifying turn, and from one another — protects test_a_named_mode_is_read_exactly_as_written (300), test_l5_plan_names_the_mode_and_the_key_just_before_the_interview_starts (347), test_l5_assist_in_a_target_naming_a_mode_carries_it_and_says_so (385), test_l5_assist_says_so_before_it_replaces_itself_with_the_session (416) — replaces test_the_invented_modes_are_none_the_harness_declares (265).
- In tests/test_tester_prompt_fixture_guidance.py: without_the_guidance (:207) — the cut is shorter than the rendering and still carries its opening and closing text — protects test_every_phrase_this_module_looks_for_is_absent_once_it_is_removed (246) — replaces test_the_control_really_removes_the_guidance_and_nothing_else (213).
- In tests/test_the_decisions_a_run_made_are_read_riskiest_first.py: beside RISKIEST_FIRST, CROSSING and TIED (:203-226), at import — the made order differs from RISKIEST_FIRST over the same names; in CROSSING the costlier decision is also the surer and was made later, and summing the levels ranks the pair the other way; TIED is equal on both levels and made in order — protects test_the_decisions_are_listed_costliest_first_then_least_sure_then_as_made (513), test_decisions_made_before_a_retry_are_named_after_it (543) — replaces test_the_decisions_are_made_in_an_order_the_report_must_not_keep (380).
- In tests/test_the_kinds_a_brief_is_filed_under_are_stated_once.py: beside INVENTED_KINDS (:205-221), at import — no invented name is a shipped kind, the names are not in sorted order, and they include both defects and non-defects — protects test_loading_fills_every_reference_with_the_vocabularys_names_in_order (272), test_each_shape_accepts_an_invented_kind_and_refuses_a_shipped_one (506), test_the_rendering_of_every_kind_says_whether_each_is_a_defect (732) and the other invented_root readers here, plus the importers (test_a_kind_missing_from_the_list_is_tried_as_an_old_name.py, test_a_filing_reader_answers_when_its_shape_cannot_be_loaded.py, test_a_renamed_kind_keeps_its_filed_briefs.py, test_a_target_declares_the_kinds_its_briefs_are_filed_under.py) — replaces test_the_built_root_declares_the_invented_kinds_and_none_shipped (254).
- In tests/test_the_post_story_inspection_reports_its_other_outcomes.py: drop_reason_names() (:630), which also runs at import through NOT_MADE — it finds a non-empty set of names, each a string on the inspection module — protects test_every_defined_reason_is_summarised_with_the_clause_it_always_had (734) (its loop over the names passes on an empty reading; test_the_summary_names_no_drop_reason_constant, the other user, goes) — replaces test_the_drop_reasons_are_read_off_the_module_and_are_strings (656).
- In tests/test_the_post_story_inspection_reports_its_other_outcomes.py: beside NOT_MADE (:710), at import — exactly one reason means the inspection produced no report — protects test_every_defined_reason_is_summarised_with_the_clause_it_always_had (734), test_the_reason_that_says_no_report_was_produced_keeps_its_clause_too (758) — replaces test_exactly_one_defined_reason_means_the_inspection_produced_no_report (713).
- In tests/test_which_tests_are_not_needed_is_the_standards_to_say.py: criteria_items (:405), before it returns — one item per criterion: every claim the criteria sentence makes lands in an item and every item carries one (so a single merged item is refused) — protects test_no_prompt_restates_the_criteria (557), test_no_schema_or_orchestration_module_holds_the_criteria (622) — replaces test_the_criteria_read_from_the_standard_are_each_of_its_criteria (416).
- In tests/test_which_tests_are_not_needed_is_the_standards_to_say.py: beside PROMPTS, VALIDATING and CODE_OWNING (:479-483), at import — VALIDATING and CODE_OWNING are each non-empty, and PROMPTS holds each shipped workflow's judging and test-owning prompts as well as the Inspector's — protects test_each_prompt_points_at_the_standards_it_is_given (538), test_the_tester_writes_no_standing_guard_for_removed_wording (681), test_the_refactor_stages_carry_a_rewritten_copy_across (803) and the other tests parametrized over the three lists (557, 607; 692, 702, 770, 926, 984; 968) — replaces test_the_prompts_read_here_cover_every_kind_of_stage_that_writes_or_judges (491).
- In tests/test_a_verdict_asks_for_the_assertion_its_repair_needs.py: test_the_instruction_names_no_stage_and_no_category (403), in its own body — each BORROWED phrase it sets aside occurs in the carrying prompt outside the instruction, so the set-aside cannot hide a route the instruction names — protects test_the_instruction_names_no_stage_and_no_category (403) — replaces test_the_borrowed_periphrases_are_the_prompts_own_vocabulary (390).
- In tests/test_prompt_workflow_ownership.py: the shipped fixture (:141), beside its existing refusal of an empty listing (:149) — among the prompts the shipped workflows name, at least one is named by exactly one workflow and at least one by more than one — protects test_every_shipped_prompt_a_workflow_names_is_named_as_the_convention_says (173) — replaces test_the_shipped_arrangement_is_worth_checking (157).
- In tests/test_a_planned_story_is_published_onto_its_item.py: the_kill_landed_before_the_child_could_write (:781), before it decides — the spawn bound is shorter than the child's sleep, which is shorter than the leader's sleep — protects test_the_kill_reaches_the_children_the_command_spawned (810) — replaces test_the_bounds_the_process_group_tests_rest_on_are_ordered (208).
- In tests/test_command_transport.py: the_kill_landed_before_the_child_could_write (:640), before it decides — the spawn bound is shorter than the child's sleep, which is shorter than the leader's sleep — protects test_the_kill_reaches_the_process_group_and_not_only_the_command (669) — replaces test_the_bounds_the_process_group_tests_rest_on_are_ordered (144).
- In tests/test_schema_inventory_location.py: test_a_manifest_entry_with_no_schema_file_fails (472), in its own body — the per-schema run's failure names the phantom entry, as the inventory run's already does (:477), so a copy that cannot run the checks at all does not satisfy it; the module's other planted controls already name their planted file (:454, :469, :492) — protects test_a_manifest_entry_with_no_schema_file_fails (472) — replaces test_the_pristine_copy_runs_the_real_checks_green (225).
- In tests/test_schema_directed_parsing.py: committed_stories (:185) — the corpus it returns is non-empty — protects that module's corpus validation — replaces test_the_corpus_discovery_finds_files_so_the_corpus_test_cannot_pass_on_zero (189).
- In tests/test_story_mandate.py: test_no_pre_era_artifact_drops_out_of_validation_for_any_other_reason (1399), in its own body before its loop — at least one committed artifact falls before the mandate era, so an empty range cannot pass it; no removed test held this, but it is the same unguarded loop the move for 1367 closes.
