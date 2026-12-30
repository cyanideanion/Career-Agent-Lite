# Career Agent Lite v0.6 Beta 2.1

Use Career_Agent_Lite.md as the single instruction file or choose a module in skills/. The full file, Search and Profile each contain the complete preferences interview. Preferences.md works independently. Supply the ZIP too if the assistant can run Python. Keep personal records separate from this public package.

## First conversation

> Interview me about my job search. Ask only what you need, separate hard filters from preferences, and save my answers as Search_Preferences_v1.json. Return the file and summarize what you recorded.

In a later chat supply your newest JSON and, if needed, a separate profile and application tracker. Ask the assistant to update the JSON for lasting changes. Use “for this search only” for temporary overrides. See prompts.md. The assistant can return a file or complete JSON text. Keep a private copy you can reuse. No database, login or background synchronization is provided.

## Running the optional tools

Python 3.10+ standard library. Run from the extracted root. Use a private working directory outside the source tree for inputs and results. Replace the paths, date and board identifiers. The scripts only process supplied records. The assistant or another collector must retrieve current listings and verify evidence.

Create a private patch containing only changed keys, for example `{"work_modes":["remote"],"ready_limit":2}`. Run the first command for initial setup and the second for a later update using a new patch. The destination must be new. Existing keys omitted from the patch are preserved. Lists and maps replace whole fields. See Preferences.md for all fields and defaults.

```sh
python screening/preferences.py --base Search_Preferences.template.json --patch ../changes.json --out ../Search_Preferences_v1.json
python screening/preferences.py --base ../Search_Preferences_v1.json --patch ../more_changes.json --out ../Search_Preferences_v2.json
```

Normalize public board exports, then pass the same private revision into all three phases. Use the actual date for each run. The sample date is illustrative. Combine normalized rows from multiple boards before discovery. For history, add --tracker PATH and --seen PATH to each screen.py call when supplied.

```sh
python screening/boards.py lever example "Example Works" ../board.json > ../raw.jsonl
python screening/screen.py discover ../raw.jsonl --as-of 2030-01-10 --preferences ../Search_Preferences_v2.json --out ../discovery
# Verify public evidence and enrich only the discovery queue, saving checked.jsonl.
python screening/screen.py verify ../checked.jsonl --as-of 2030-01-10 --preferences ../Search_Preferences_v2.json --out ../verified
# Evaluate only the verified queue privately, saving evaluated.jsonl.
python screening/screen.py decide ../evaluated.jsonl --as-of 2030-01-10 --preferences ../Search_Preferences_v2.json --out ../decisions
python -B -m unittest discover -s screening -v
```

## Data contract

- boards.py accepts greenhouse, lever and ashby. It keeps source metadata separate from the user's choices. Other sources can supply equivalent JSONL, one object per line. Include employer, title, url and stable req or provider/board/posting_id. Use a unique posting URL. Keep aliases and prior posting keys private. Tracker input is Markdown with a “## Applications” section and columns number, employer, title, linked posting or Job #, status. Seen input is JSONL using the same identity fields as jobs.
- For discovery use location, locations, work_mode, commitment, salary_currency, salary_unit, salary_max, requirements_text and keywords where available. Use normalized employment_types plus types_complete=true only after confirming all applicable types. For on-site and hybrid screening set locations_complete=true only after expanding accepted region aliases and confirming all sites. For remote jobs supply confirmed excluded_remote_regions using the same jurisdiction labels as remote_regions. Partial metadata remains for verification. Avoid geography guesses. A work mode alone cannot prove local eligibility.
- Preserve input records when enriching them. Supply original and date_source for verified first publication. Use seen or min_age_days plus seen_source for older evidence. Use applicants, count_source, count_date and lower_bound where available. Use ISO calendar dates. Capture deadline, review_date and review_started when known. Public exceptions require public_employer, review_after_close, review_policy_url and deadline. Attach source details in crosscheck, duties and requirements. Set official, exact, open, checked (date), source_filters_pass, location_ok and pay_ok from verified evidence only. Mark uncertain hard checks unresolved. Assess conditions in additional_constraints manually.
- For private decisions add eligibility, scope_ok, assessment, major_gap and levels (three integers 0–3 in rubric order). Use a distinct assessment for each role. Never set eligibility from the preferences file alone. Rank ties with priorities. The score is a heuristic. Missing evidence can prevent a recommendation.
- Each output directory contains queue.jsonl, audit.jsonl and summary.json. All outputs are private. The default 24/6/3 limits are adjustable. The shared settings.json contains neutral personal fields and workflow defaults. Private revisions take precedence. Tests use synthetic records. The large synthetic batch checks queue sizes, without establishing real-world search recall or response rates.
