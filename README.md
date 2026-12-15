# LeadFlow AI
**Portfolio case study | Python · Streamlit · Playwright**

LeadFlow AI is a local prototype for researching business leads, checking their public websites, and preparing evidence-backed review records. It can draft outreach for a human to review, but it does not send email.

## Start here

- See the [synthetic QA walkthrough](#synthetic-qa-walkthrough) for how a reviewer would handle missing evidence and uncertain contact details.
- Read the [implementation notes](https://github.com/Bilalshaikh32/Bilal_Portfolio/blob/main/docs/LeadFlowAI_README_DRAFT.md) for the original project scope. Their setup commands refer to the private source, not this repository.

## What the prototype does

1. Pulls business records from a configurable places-data provider.
2. Audits available public websites for basic page metadata, HTTPS and contact or navigation indicators.
3. Uses Playwright to capture screenshots where permitted and available.
4. Prepares AI-assisted drafts from audit findings for human review.
5. Exports structured records to Excel and saves checkpoints so interrupted runs can resume.

A website finding is not proof that a business email is valid. The review recommendation is to keep records pending when the public source, contact validation, or site evidence is incomplete, and to keep audit facts separate from AI-generated text.

## Synthetic QA walkthrough

All records and outcomes below are fictional. The Actual column illustrates what a reviewer might observe; these are **not executed test results**.

| Case | Expected | Actual (illustrative) | Review |
| --- | --- | --- | --- |
| LF-01: Screenshot unavailable | Keep the lead record, record the missing screenshot, and avoid conclusions based on it. | The row is present and notes that no screenshot was captured. | Pass |
| LF-02: Business email has no validated public source | Keep the contact pending review; do not mark it outreach-ready. | The export incorrectly shows the contact as outreach-ready. | Fail: correct the review status before sharing the export. |
| LF-03: Run interrupted before the last audit | Resume from the checkpoint and check that every expected lead is represented once. | The workbook contains a duplicate lead after resume. | Fail: reconcile the rows before relying on the report. |

### Manual QA checklist

- [ ] Compare one exported row to the source record, including the website, audit status and any contact evidence.
- [ ] Try a missing or inaccessible website and check that the result records uncertainty rather than guessing.
- [ ] Interrupt a run, resume from a checkpoint, and reconcile exported rows against known inputs.
- [ ] Inspect an AI draft for unsupported claims and confirm it stays a draft.
- [ ] Check the final workbook for missing fields, duplicate records and leaks of credentials or private data.

## Public scope

This repository documents the project. It does not contain application source, a live demo, real customer or lead data, provider credentials or executed QA results. The prototype's full workflow needs local setup, provider access and a configured browser. This is separate from the n8n lead-qualification demo.
