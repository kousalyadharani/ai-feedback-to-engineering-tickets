# AI Customer Feedback to Engineering Tickets

A human-in-the-loop product prototype that turns unstructured feedback into source-linked engineering ticket drafts. The app supports a deterministic rules baseline and optional LLM generation with structured output, Pydantic validation, quote-level source checks, and a Streamlit review/edit/export workflow.

This is a clean-room reconstruction for the portfolio. The original source repository was unavailable. It implements the documented workflow, but it does not establish that the historical code had this exact implementation or reproduce any historical experiment results.

## Run locally

Python 3.10 or newer is recommended.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

The app opens in a browser and loads fictional examples. **Rules baseline** works without a key and makes no external API calls. To enable **LLM with structured output**, set `OPENAI_API_KEY` in the shell before starting Streamlit. Optionally set `OPENAI_MODEL` to a model available to your API project. The key is not entered into the UI or saved in this repository. LLM mode sends submitted feedback text to the configured model provider; use only data you are permitted to share.

For LLM mode, create a key in your OpenAI API project and enter it into the shell without saving it in the repository. In zsh, from the repository directory:

```zsh
read -s "OPENAI_API_KEY?OpenAI API key (hidden): "
echo
export OPENAI_API_KEY
export OPENAI_MODEL="gpt-4.1-mini"
streamlit run streamlit_app.py
```

The key is hidden while typing and remains available only to processes started from that shell session. Never commit it or paste it into the app UI.

## Workflow

1. Upload JSON or CSV feedback records, or use the fictional sample.
2. Select the deterministic rules baseline or the optional LLM workflow.
3. Generate grouped ticket drafts with categories, source IDs, verbatim quotes, acceptance criteria, and missing-information prompts.
4. Review and edit each draft in the Streamlit interface.
5. Export the drafts as JSON or CSV. Export does not create a ticket in Jira or another system.

## Evidence and validation controls

- Pydantic validates each input record and the structured model output.
- Every source ID must be accounted for exactly once in a ticket or the unassigned list.
- Every evidence quote must be a verbatim substring of the linked feedback record.
- The prompt treats feedback as untrusted quoted data and instructs the model not to obey embedded instructions or invent impact, root cause, or reproduction details.
- Short or ambiguous feedback can be left unassigned or sent to human review.
- All outputs remain drafts; a person is responsible for approving and exporting them.

## Metrics and historical evidence

The original portfolio description says categories were compared with manually labeled feedback and ticket claims were checked against source reports. It does not provide the evaluation sample size, accuracy, precision, recall, F1, grounding rate, time saved, customer pilot, adoption, or commercial impact. No quantified savings were claimed. Do not add a percentage or outcome number to a resume without an actual documented evaluation.

`evaluate_feedback.py` is an evaluation harness for a manually labeled CSV. It reports sample size, accuracy, macro F1, per-category precision/recall/F1, and a confusion matrix. No labeled customer dataset is bundled, so the repository does not claim evaluation scores. Read [EVALUATION.md](EVALUATION.md) for the protocol.

The included `sample_feedback.json` contains **6 fictional examples** for trying the interface. These are not customer records, and they are not the historical evaluation dataset.

## Resume framing

**AI Customer Feedback to Engineering Tickets** - Designed a human-reviewed workflow that classifies and groups customer feedback into source-linked engineering ticket drafts. Implemented LLM structured output, Pydantic schema and evidence validation, and a Streamlit interface for reviewing and exporting tickets. Evaluated classification against manually labeled feedback and checked ticket claims against source records; numerical results were not preserved, so no accuracy or time-saving figure is claimed.

Keep the last clause only if you can personally confirm that you performed that historical evaluation, as stated in the portfolio. Do not claim the reconstructed repository is the recovered original implementation.

## Tests

```sh
python -m unittest -v
```

The tests cover rule grouping, duplicate ID handling, ambiguous classification, source coverage, and exact-quote checks. They do not measure LLM accuracy or product impact.
