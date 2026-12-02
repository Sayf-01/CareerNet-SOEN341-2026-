# AI Feature Validation

**Sprint 4 · YO-14 · CareerConnect SOEN341 · November 30, 2026**

## Scope and method

This report validates the backend behavior of resume feedback (YO-10 / LA-10)
and job recommendations (YO-11 / LA-12) at commit `8455f52` on
`docs/YO-14-ai-validation`. It includes the merged YO-11 and YO-13 changes.
The separate YO-12 pull request was excluded. The Sprint 4 kickoff assigns this
report to YO-14. The available repository documentation did not contain a
separate YO-14 acceptance checklist. The job matching matrix also references
the published AT-7 acceptance scenarios.
[Sprint 4 kickoff](Meeting%20Minutes/2026-11-16%20Sprint%204%20kickoff.md) ·
[AT-7](https://github.com/Sayf-01/CareerNet-SOEN341-2026-/issues/225)

The local runs used Python 3.14 on Windows, pytest, FastAPI's test client, an
in-memory SQLite database, and fictional fixtures. Both AI modes defaulted to
`fake` for these runs, with the API key and model empty and dotenv loading
disabled. Individual tests used dummy configuration and mocked provider calls
or service boundaries to exercise real-mode application logic. YO-14 made no
live Gemini calls. The matrices describe observed automated assertions. The
implementation and privacy descriptions draw on source inspection unless a
test or external run is cited.
[Test setup](../backend/tests/conftest.py) · [Testing guide](TESTING.md)

### Commands and local results

Run from `backend/` with the project dependencies installed. The shell setup
below is equivalent to the environment used for the Windows runs.

```sh
export AI_FEEDBACK_MODE=fake AI_MATCHING_MODE=fake AI_API_KEY='' AI_MODEL=''
export PYTHON_DOTENV_DISABLED=1

python -m pytest -q -p no:cacheprovider \
  tests/test_ai_feedback.py tests/test_ai_matching.py \
  tests/test_resume_feedback.py tests/test_recommendations.py \
  tests/test_resume_feedback_schema.py tests/test_resume_text.py \
  tests/test_job_candidates.py tests/test_resumes.py tests/test_edge_cases_sprint4.py

python -m pytest -q -p no:cacheprovider
```

| Run | Observed result |
|---|---|
| Focused backend suite | 155 passed in 7.66s |
| Full backend suite | 363 passed in 40.63s |

## Resume feedback

`POST /api/v1/resumes/{resume_id}/feedback` gives the signed-in resume owner
structured suggestions on an uploaded resume. Uploads accept PDF and Word
files up to 5 MB. Feedback extracts text from PDF and DOCX, rejects legacy DOC
and files with fewer than 50 cleaned characters, and caps extracted text at
12,000 characters. The response has `summary`, `strengths`, `improvements`
(each with `title` and `suggestion`), `missing_sections`, `keywords`, and
`mode` (`ai` or `fake`). The schema caps the summary at 800 characters, the
first three lists at eight items each, and keywords at 15. Improvement titles
and suggestions are capped at 120 and 600 characters respectively.
[Resume router](../backend/App/routers/resumes.py) ·
[Text extraction](../backend/App/services/resume_text.py) ·
[Response schema](../backend/App/schemas/resume_feedback.py)

Fake mode returns canned sample feedback after file validation and extraction.
It also applies when real mode is requested without an API key. Configured
real mode sends the extracted text to Gemini and validates the returned JSON.
A missing model with a configured key, provider failure, or invalid model
response becomes a generic 503. That failure path does not return fake
feedback. The endpoint limits requests to five per user per hour.
[Feedback service](../backend/App/services/ai_feedback.py) ·
[Rate limiter](../backend/App/core/rate_limit.py)

### Resume feedback validation matrix

| Scenario | Observed automated result | Representative evidence |
|---|---|---|
| Readable PDF and DOCX | Both returned 200. PDF returned fake mode and the expected response fields. DOCX extraction includes table cells. | [Endpoint tests](../backend/tests/test_resume_feedback.py) · [Extraction tests](../backend/tests/test_resume_text.py) |
| Empty, unsupported, or unreadable inputs | Empty uploads, wrong file type, and uploads over 5 MB returned 422. A textless PDF and legacy DOC returned a generic 422 at feedback time. Extraction rejected corrupt PDF bytes and enforced the text cap. | [Upload tests](../backend/tests/test_resumes.py) · [Endpoint tests](../backend/tests/test_resume_feedback.py) · [Extraction tests](../backend/tests/test_resume_text.py) |
| Authorization and safe response | Missing token returned 401. Another user's resume and a missing resume returned 404. The fake response omitted the tested private resume strings. | `test_someone_elses_resume_gives_404` and `test_response_does_not_contain_the_resume_text` in [endpoint tests](../backend/tests/test_resume_feedback.py) |
| Fake and mocked real modes | Missing key produced sample feedback. Valid mocked JSON, including fenced JSON, produced an `ai` response. Oversized fields were capped and the provider request used a 20-second HTTP timeout setting. | `test_fake_mode_without_api_key`, `test_gemini_provider_success`, and `test_overlong_lists_are_truncated` in [service tests](../backend/tests/test_ai_feedback.py) |
| Provider and parser failures | Mocked timeouts, HTTP errors, malformed JSON, and missing fields raised `AIUnavailableError`. The endpoint mapped a simulated service failure to a generic 503. | [Service tests](../backend/tests/test_ai_feedback.py) · `test_ai_unavailable_gives_503` in [endpoint tests](../backend/tests/test_resume_feedback.py) |

## Job recommendations

`GET /api/v1/jobs/recommendations` ranks existing postings for a signed-in job
seeker with skills or a headline. It considers up to 30 open jobs the seeker
has yet to apply to, newest first, and may use readable text from the latest
resume. The response envelope contains `items`, `mode`, `resume_used`, and
`message`. Each item has `job_id`, `title`, `company`, `location`,
`category`, `score`, and `reasons`. The router and schema retain the LA-12
contract, including the `ai`, `fake`, and `fallback` mode values.
[Jobs router](../backend/App/routers/jobs.py) ·
[Candidate selection and scoring](../backend/App/services/job_candidates.py) ·
[Response schema](../backend/App/schemas/job_recommendation.py)

Fake mode uses keyword scoring from skills, headline, and location. A missing
API key also selects fake mode. Configured real mode sends sanitized profile
fields and candidate snippets to Gemini. The service takes job metadata from
the candidate records and filters before sorting by descending score and
keeping up to five. Malformed or unusable responses, missing model
configuration, and provider errors raise `MatchingUnavailableError`. The
endpoint then returns keyword results with `mode: fallback` and
`resume_used: false`. An unreadable optional resume is skipped. The endpoint
has its own five-per-hour limit.
[Matching service](../backend/App/services/ai_matching.py) ·
[Jobs router](../backend/App/routers/jobs.py)

### Job recommendation validation matrix

| Scenario | Observed automated result | Representative evidence |
|---|---|---|
| Candidate eligibility | Applied-to and closed jobs were excluded. Candidate order and limits held, and another user's application did not hide a job. | [Candidate tests](../backend/tests/test_job_candidates.py) · `test_applied_jobs_never_appear` in [endpoint tests](../backend/tests/test_recommendations.py) |
| Invented or duplicate jobs | Unknown and incorrectly typed IDs were dropped. Only the first valid recommendation for a duplicate ID survived. | `test_jobs_not_offered_are_dropped` and `test_first_valid_duplicate_wins` in [matching tests](../backend/tests/test_ai_matching.py) |
| Unsupported qualifications and evidence | Generic or cross-job evidence, invented certification, unsupported degree, and unsupported employment claims were rejected. Grounded FastAPI, Toronto, and PostgreSQL paraphrases survived. | `test_reasons_require_concrete_evidence_from_the_corresponding_job`, `test_unsupported_high_risk_claims_are_rejected`, and `test_grounded_paraphrases_are_retained` in [matching tests](../backend/tests/test_ai_matching.py) |
| Output constraints | Invalid score types were dropped and out-of-range integers clipped to 0–100. Overlong reasons were rejected. Jobs needed a valid reason and kept at most three. The top five were selected by descending score after filtering the entire reply. | `test_invalid_scores_are_dropped`, `test_scores_are_kept_between_0_and_100`, `test_rejects_overlong_reasons_and_keeps_first_three_valid_reasons`, and `test_filters_and_sorts_before_taking_top_five` in [matching tests](../backend/tests/test_ai_matching.py) |
| Endpoint contract, modes, and access | The response retained the LA-12 fields. Tests covered fake mode, a validated mocked AI response, resume handling, 401 for missing auth, 403 for recruiters, 409 for missing profile inputs, and 429 on the sixth request. | [Endpoint tests](../backend/tests/test_recommendations.py) |
| Failure and fallback | Invalid JSON, malformed response shapes, incomplete fences, and network errors raised the service error. A mocked response containing only invented or unsupported results returned keyword fallback through the endpoint. | [Matching tests](../backend/tests/test_ai_matching.py) · `test_provider_answer_with_no_valid_matches_uses_keyword_fallback` in [endpoint tests](../backend/tests/test_recommendations.py) |
| Prompt privacy and deterministic scoring | The mocked request contained only allowlisted fields, respected the text caps, and excluded tested identifiers. Repeated fake calls returned identical keyword results and bypassed the provider. | `test_prompt_only_contains_safe_fields` and `test_fake_mode_is_deterministic_and_never_calls_provider` in [matching tests](../backend/tests/test_ai_matching.py) |

## Privacy and security assessment

- **Resume feedback.** The router checks ownership and uses generic extraction
  and provider errors. The inspected path does not persist generated feedback
  or explicitly log resume text. In real mode it sends cleaned resume text to
  Gemini without redacting contact details. The fake-response privacy test
  establishes that the sample response omits the tested strings. It does not
  establish that real generated feedback cannot repeat them.
- **Job recommendations.** The prompt allowlists headline, summary, skills,
  location, and resume text. It caps the headline at 300 characters, summary
  at 600, skills at 30 entries, location at 100 characters, and resume text at
  3,000 characters. It sends candidate IDs, titles, companies, locations,
  categories, and descriptions capped at 400 characters. Known identity
  fields are used locally for redaction alongside common contact patterns.
  The redaction is heuristic, and posting text is passed through as supplied.
- **Both features.** The provider key goes in a request header, and the prompt
  tells the model to treat source text as data. Prompt instructions alone do
  not guarantee injection resistance. The rate limits are in memory and reset
  on process restart. Production logging and provider-side retention were
  outside this validation.
[Feedback service](../backend/App/services/ai_feedback.py) ·
[Matching service](../backend/App/services/ai_matching.py) ·
[Rate limiter](../backend/App/core/rate_limit.py)

## Separate Sprint 4 evidence

LA-15 reports **20 of 20 fake-mode tests passed** and **14 of 14 cases
passed** in its November 30 manual real-mode validation using
`gemini-3.5-flash-lite`. Those are teammate-reported results from a separate
branch, outside the local counts above. The real-run script calls the services
directly, and the reported case total includes inputs blocked before Gemini.
The report describes normal feedback on the tested injection resume, weak or
zero-score job matches, and small ranking-score changes below the top results.
It also shows examples of generated feedback repeating names or locations from
sample resumes. This is limited evidence about those fixtures and the tested
model, with no guarantee for other input or model versions.
[LA-15 validation report](https://github.com/Sayf-01/CareerNet-SOEN341-2026-/blob/f690ca4f6c9de2854df78bcbb166a72e2b6c56fb/Documentation/AI%20Validation%20Results.md)

AT-7 records a teammate's manual dashboard pass for six job-matching
scenarios. YO-14 independently checked the corresponding backend behaviors
with mocks. Dashboard labels, navigation, and the browser workflow were
covered by the teammate's report and were not rerun here.
[AT-7 acceptance record](https://github.com/Sayf-01/CareerNet-SOEN341-2026-/issues/225)

## Limitations and conclusion

- Resume feedback requires readable text. Scanned PDF pages without a text
  layer need OCR elsewhere, and legacy DOC requires conversion. JSON validation
  enforces response shape and limits, with no general fact-checking or
  generated-output redaction.
- The job ID check deterministically blocks IDs outside the candidate set.
  Reason validation uses word evidence, selected paraphrase mappings, and
  patterns for unverifiable claims. It can reject valid unfamiliar phrasing or
  miss a misleading relationship between supported terms. Real mode can keep
  a valid zero-score item. Keyword scoring excludes zero-score jobs.
- These runs establish backend behavior for the tested inputs. Broad model
  quality, live latency, provider availability, and resistance to unseen
  injection attempts remain unverified by YO-14.

Both backend features passed the focused and full automated runs. Resume
feedback handled supported files and surfaced safe errors. Job matching
preserved the LA-12 contract, rejected invented jobs and the tested unsupported
claims, and returned keyword results when the model output was unusable.
