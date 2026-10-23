# AI Marketing Studio — Complete Project Handover & Workspace Migration

- **Timestamp:** 2026-10-15 UTC
- **Dedicated Workspace Root:** `<USER_HOME_DIR>/workspaces/ai-marketing-studio`
- **Legacy Path Symlink:** `<USER_HOME_DIR>/Projects/ai-marketing-studio` -> `<USER_HOME_DIR>/workspaces/ai-marketing-studio`
- **Jetski Workspace Project ID:** `c7651769-3698-5f97-8410-d1c4589141ef`
- **Primary Historical Conversation:** [`a61c4a3c-97a6-4665-91f8-b64899789c6c`](conversation://a61c4a3c-97a6-4665-91f8-b64899789c6c) (`113` total matching brain trajectories)
- **Full Verbatim Prompt Log:** See `PROMPTS_HISTORY.md` and `.gemini/handoffs/2026-10-15-ai-marketing-studio-migration-handover.md`

---

## 1. Architecture & Current State Summary

- **Overview:** Customer-agnostic enterprise autonomous marketing production suite built on an infinite visual canvas with Gemini multimodal reasoning, Veo 3.1 video generation, Chirp 3 HD multilingual synthesis, and turnkey Cloud Run deployment.
- **Runtime & Integration:** Dual-remote Git repository (`cloud-gtm/ai-marketing-studio` + `gmilen-sketch/ai-marketing-studio`) with `deploy_to_project.sh` and `run_10_journeys.py` E2E suite.
- **Key Entry Files:** `server.py`, `run_10_journeys.py`, `setup_bigquery_marketing_dataset.py`, `deploy_to_project.sh`, `README.md`

## 2. Quick Verification Command

```bash
python3 -m py_compile server.py run_10_journeys.py setup_bigquery_marketing_dataset.py && git status --short
```

## 3. Extracted Historical User Prompts (From Previous Main Workspace)

- **`2026-08-20`** — [`a61c4a3c`](conversation://a61c4a3c-97a6-4665-91f8-b64899789c6c): *"you have a goal to polish the deployment script of this project, deploy and destroy in secondtestproject until it works  https://github.com/gmilen-sketch/ai-marketing-studio/blob/main/deploy_to_project.sh  here is a running app for your ref"*
- **`2026-08-21`** — [`8b83f3bd`](conversation://8b83f3bd-9521-4f7f-9719-529bd6434457): *"1. Navigate to https://github.com/cloud-gtm/ai-marketing-studio/pull/new/feat/update-studio-v2 2. Set the Pull Request title:    feat: Sync Latest Studio Asset Library, Topbar Refactor & Validated Deploy Pipeline 3. Set description:    ### "*
- **`2026-08-21`** — [`055583d2`](conversation://055583d2-f871-4b38-8151-1d94640e7541): *"1. Navigate to https://github.com/cloud-gtm/ai-marketing-studio 2. Click on the gear icon or 'About' settings on the right sidebar to edit repository details. 3. Add the topic: spark-build 4. Save the changes. 5. Confirm that the topic 'spa"*
- **`2026-08-21`** — [`2b7590a1`](conversation://2b7590a1-1a1e-484d-8e1c-eb995f51a545): *"1. Navigate to https://github.com/cloud-gtm/ai-marketing-studio/pull/new/feat/spark-build-init 2. Set the Pull Request Title to:    feat: Add Turnkey Cloud Run Deployment Pipeline and SPARK Build Asset Suite 3. Fill the Pull Request descrip"*
- **`2026-08-21`** — [`7eed913c`](conversation://7eed913c-1b1b-4c18-8165-c469630479cf): *"Navigate to https://github.com/cloud-gtm/ai-marketing-studio/pull/5/checks?check_run_id=96711868580 and read the exact text and error message displayed in the CLA check details. Return the missing contributor name/email and instructions sho"*
- **`2026-08-21`** — [`24659f5d`](conversation://24659f5d-1d39-4667-b979-1079b216ece4): *"1. Navigate to https://goto.google.com/prinfo/github.com%2Fcloud-gtm%2Fai-marketing-studio%2Fpull%2F5 2. Inspect the CLA scan details for PR #5. 3. Look for the override / whitelist / approve button, checkbox, or action (such as 'Override C"*

## 4. Immediate Next Steps in This Workspace

1. Resolve unresolved merge header line in `README.md` and scrub any internal model codenames from public `origin/main`.
2. Run `python3 -m pytest` / `run_10_journeys.py` against test GCP project before tagging next Cloud-GTM release.
