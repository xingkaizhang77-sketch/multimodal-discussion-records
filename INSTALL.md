# Install

## Codex Skill Installation

Install the repository as:

```text
~/.codex/skills/multimodal-discussion-records
```

Using Git:

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/xingkaizhang77-sketch/multimodal-discussion-records.git \
  ~/.codex/skills/multimodal-discussion-records
```

If the directory already exists:

```bash
cd ~/.codex/skills/multimodal-discussion-records
git pull
```

Restart Codex or open a new Codex thread so the skill list is refreshed.

## Verify

From the skill directory:

```bash
python3 scripts/discussion_records.py doctor
```

Expected result:

- Python is detected.
- The policy file under `configs/` is found.
- Optional command-line tools are reported as `OK` or `missing`.

Missing optional tools do not prevent text-only inventory and authoring packet
generation.

## Minimal Test

```bash
python3 scripts/discussion_records.py run-all \
  --input tests/smoke \
  --work-dir /tmp/mdr-smoke \
  --slug smoke \
  --domain-profile general \
  --expand-archives
```

Then inspect:

```text
/tmp/mdr-smoke/compose/authoring-packet.txt
/tmp/mdr-smoke/handoff/llm-context-pack.txt
/tmp/mdr-smoke/deliverables/WRITE_FINAL_NOTE.txt
```

The smoke run prepares authoring materials. It does not write the final
discussion prose automatically.
