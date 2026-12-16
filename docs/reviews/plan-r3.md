# Independent implementation plan review — Round 3

**Disposition: Changes required before approval.**

Three previous findings are resolved and two are partially resolved. I identified two new P2 findings.

I reviewed the revised plan, previous reviews, review log, research documentation and supplied JSON evidence. No files were modified.

## 1. Previous findings verification

| ID | Status | Reason |
|---|---|---|
| PLAN-2 | **Resolved** | §§1, 10 and 20 correctly distinguish 407 API-confirmed weekly matches, 63 API-confirmed Open matches and two pending IDs, with acceptance measured after enrichment. |
| PLAN-7 | **Resolved** | §9 defines canonical lanes, preserves raw identifiers, specifies independent positional verification and disables lane statistics until the mapping passes fixture tests. |
| PLAN-10 | **Resolved** | §10 explicitly permits numbering gaps, preserves source numbering, rejects duplicate numbers and includes match `85835174` as a regression fixture. |
| PLAN-11 | **Partially resolved** | §§17 and 20 establish cumulative phase-specific journeys, but §20 still requires JSON exports under B/C despite §13 classifying F13 as stretch. |
| PLAN-12 | **Partially resolved** | §10 introduces persistent weekly retry state and separate execution modes, but its sequence diagram still performs API ingestion on merge, contradicting the offline merge requirement. |

### Outstanding PLAN-11 — Fallback acceptance remains inconsistent

**Severity:** P2 — Medium

Section 13 limits outcome B to P0 pages plus search and explicitly makes F10–F17 stretch. Outcome C inherits B. However, §20 requires public JSON exports (F13) for phase 4 under both fallback outcomes.

Consequently, the reduced-scope implementation can still fail acceptance for omitting a feature explicitly designated optional.

**Recommended remediation:** Either include F13 explicitly in the mandatory fallback scope or remove it from mandatory B/C acceptance. Clarify that F12 search is an exception to the F10–F17 stretch range.

### Outstanding PLAN-12 — Merge and synchronization triggers conflict

**Severity:** P2 — Medium

The §10 sequence diagram specifies ingestion on merge to `main`, followed by API requests for new IDs. The subsequent execution-mode specification requires every merge to run an offline `build` with zero API calls. The §9 status table also continues to describe pending games as retried every run.

These instructions prescribe different behavior for the same trigger. Implementing the diagram violates offline-build guarantees. Implementing only the prose can leave newly approved discoveries waiting until the following weekly synchronization.

**Recommended remediation:** Define one authoritative trigger sequence. Specify when newly approved registry entries receive their first enrichment, restrict network calls to `sync`, and update the diagram and status table accordingly.

## 2. New findings

### PLAN-13 — Hero pick-rate denominator is incorrect under side filtering

**Severity:** P2 — Medium

**Affected sections:** §7 Filtering model, §11 Statistical definitions, §12 Site map.

**Description:** The filtering specification allows side selection on hero pages, while the hero pick-rate formula counts appearances by either side. That formula does not define the side-specific numerator required by the filter.

**Evidence:**

- §7 includes side among the supported filtering dimensions and applies these scopes to hero entity pages.
- §11 defines hero pick rate as matches with the hero picked by either side divided by matches in scope.
- In the supplied payload for match `152324662`, hero `67` appears exclusively on Team1. Hero `25` appears exclusively on Team0.

For a one-match scope restricted to Amber (Team0), hero `67` should have a 0% pick rate and hero `25` a 100% pick rate. The documented either-side formula produces 100% for both if applied to the selected match set.

**Practical impact:** Side-specific hero statistics can report opposing-team selections as picks for the selected side, producing misleading hero preference and broadcast analytics.

**Recommended remediation:** Define pick rate as the number of distinct eligible matches containing the hero on the selected side divided by the number of eligible matches in the scope. Retain the either-side definition when no side is selected. Include both cases in the SQL/TypeScript differential tests and exclude `eligible_no_sides` games from side-filtered denominators.

### PLAN-14 — Flat Open records lack a defined structural registry representation

**Severity:** P2 — Medium

**Affected sections:** §9 Database schema, §10 Discovery and structural validation, §20 Phase 2 acceptance.

**Description:** The plan recognizes flat Open records without team or series information and assigns them an eligibility status, but the registry schema still requires a series relationship and a series-derived game key. No representation is defined for a game whose series and participating teams are unknown.

**Evidence:**

- §9 defines `game_key` as `<series_id>-g<n>` and places every game under a series containing `team_a` and `team_b`.
- §10 requires teams to resolve through date-bounded aliases during structural validation.
- The supplied `dl_dlns/matches.json:4758` includes match `85619599` as a flat qualifier record with no team names or parent series.
- The feed contains 50 flat records. After collapsing the duplicate `85822371`, 49 unique matches depend exclusively on this representation.

The `eligible_no_sides` status establishes statistical eligibility but does not resolve the missing structural relationships required before enrichment.

**Practical impact:** A literal implementation can reject these records during offline validation or fabricate team and series relationships to satisfy the schema. Either outcome compromises the intended historical import or the integrity of tournament metadata.

**Recommended remediation:** Define an explicit representation for ungrouped games, such as nullable `series_id` with a stable event-and-match-derived game key. Permit missing team relationships for these records, require event and source provenance, and specify how later discovery attaches a known series without duplicating the game. Add a structural regression fixture using `85619599`.

## 3. Review conclusion

| Category | Count |
|---|---:|
| Previous findings resolved | 3 |
| Previous findings partially resolved | 2 |
| New P0 findings | 0 |
| New P1 findings | 0 |
| New P2 findings | 2 |

The historical availability counts and lane-verification approach are now satisfactory. The remaining issues concern execution-mode consistency, fallback acceptance, side-filtered statistics and the structural representation of incomplete historical records.