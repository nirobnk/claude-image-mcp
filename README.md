# imagegen-bridge

**Image generation for Claude, on your own ChatGPT plan.**

Claude can't make images by itself. The OpenAI Codex CLI can, and it runs on your
ChatGPT subscription. `imagegen-bridge` connects the two: Claude asks, Codex makes
the image with ChatGPT image generation, and the file is saved on your computer.

- No OpenAI API key and no per-image API bill.
- Each user runs it with **their own** Codex login on **their own** computer.
- Built to use as little Claude usage as possible.
- Python standard library only. Nothing to `pip install`.

> Not affiliated with, endorsed by, or sponsored by OpenAI or Anthropic.
> "ChatGPT", "Codex" and "Claude" are trademarks of their owners.

## How it saves Claude usage

| Without it | With imagegen-bridge |
|---|---|
| Claude writes long, detailed prompts | Claude sends a 1-2 sentence brief. ChatGPT writes the detailed prompt on your ChatGPT quota. |
| Claude describes the same character every time | **Presets** store a character, style and reference images once. |
| One image per request | Up to **4 variants** in one call. |
| Claude downloads and looks at each image | Images **open on your computer**. Claude only gets the file path. |
| Claude involved every time | A **command line** mode with zero Claude usage. |

## Requirements

- macOS or Linux with `python3` 3.8+
- [Codex CLI](https://developers.openai.com/codex/cli): `npm i -g @openai/codex`
- Signed in with ChatGPT: `codex login`, on a plan that includes Codex image generation
  (for example Plus or Pro). Each image counts toward your Codex usage limits.
- Claude Code or the Claude desktop app

## Install

**Claude Code:**

```
/plugin marketplace add OWNER/imagegen-bridge
/plugin install imagegen-bridge@imagegen-bridge
```

**Claude desktop app:** download this repo as a ZIP, rename it to `imagegen-bridge.plugin`,
and add it from the Plugins page. Or add the marketplace `OWNER/imagegen-bridge`.

Restart Claude, then ask: *"Make an image of a lighthouse at sunset, 16:9."*

## Tools

| Tool | What it does |
|------|--------------|
| `generate_image` | Makes or edits images from a short brief. Preset, exact text, aspect ratio, 1-4 variants, reference images. |
| `check_image` | Waits for a job that is still running. |
| `list_images` | Lists the newest images. |
| `list_presets` | Lists saved characters/styles. |
| `save_preset` | Saves a character/style with reference images, once. |

## Presets

Presets live in `~/codex-images/presets.json`. Reference images live in
`~/codex-images/references/`. Copy [`examples/presets.example.json`](examples/presets.example.json)
to start, or just ask Claude: *"Save a preset called farmer from this character sheet."*

## Command line (no Claude at all)

```
python3 server/server.py "an old farmer leaning on a shovel at a barn" -p farmer -t "HELLO" -r 4:5 -n 2
python3 server/server.py --presets
```

Options: `-p` preset, `-t` exact text in the image, `-r` aspect ratio, `-n` variants (1-4),
`--ref` extra reference image, `--name` file name.

## Settings

Set these in `.mcp.json` (or as environment variables for the command line):

| Variable | Default | Meaning |
|---|---|---|
| `IMAGE_OUTPUT_DIR` | `~/codex-images` | Where images and presets are saved |
| `OPEN_IMAGES` | `1` | Open finished images on the computer (`0` = off) |
| `MAX_PARALLEL` | `2` | Images Codex makes at the same time |
| `CODEX_BIN` | auto | Full path to `codex` if it isn't found |
| `CODEX_TIMEOUT_SECONDS` | `600` | Max time per image |

## Troubleshooting

- **"Codex CLI not found"**: run `which codex` in Terminal and put that path in `CODEX_BIN`.
- **No image produced**: run `codex login status`. It should say you're logged in with ChatGPT.
  Check that your plan includes Codex image generation.
- **"Reference image not found"**: reference paths must be on the same computer. Run `list_presets` to see missing files.

## Tests

```
python3 tests/test_server.py
```

The tests use a fake Codex, so they don't use your quota.

## Responsible use

You are responsible for following OpenAI's terms and usage policies. This tool only
runs the official Codex CLI with your own login. Don't share your login or use this
to resell access to your account.

## License

[MIT](LICENSE) © 2026 Buddhika Niroshan Kumarasinghe
