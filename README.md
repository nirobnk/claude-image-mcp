<p align="center"><img src="assets/icon.png" width="120" alt="claude-image-mcp logo"></p>

# claude-image-mcp: Image Generation MCP Server for Claude (ChatGPT / GPT Image via Codex CLI, no API key)

[![tests](https://github.com/nirobnk/claude-image-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/nirobnk/claude-image-mcp/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
![MCP server](https://img.shields.io/badge/MCP-server-blue)
![Claude plugin](https://img.shields.io/badge/Claude-plugin-orange)
![No API key](https://img.shields.io/badge/OpenAI_API_key-not_needed-brightgreen)

**Generate and edit images in Claude Desktop and Claude Code with ChatGPT image generation
(GPT Image), using your existing ChatGPT Plus/Pro subscription instead of the OpenAI API.**

Claude can't make images by itself. The OpenAI Codex CLI can, and it runs on your
ChatGPT subscription. `claude-image-mcp` is a free, open-source **MCP server and Claude
plugin** that connects the two: Claude asks, Codex makes the image with ChatGPT image
generation (`$imagegen`, gpt-image), and the file is saved on your computer.

- No OpenAI API key and no per-image API bill.
- Each user runs it with **their own** Codex login on **their own** computer.
- Built to use as little Claude usage as possible.
- Python standard library only. Nothing to `pip install`.

> Not affiliated with, endorsed by, or sponsored by OpenAI or Anthropic.
> "ChatGPT", "Codex" and "Claude" are trademarks of their owners.

## How it saves Claude usage

| Without it | With claude-image-mcp |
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
/plugin marketplace add nirobnk/claude-image-mcp
/plugin install image-gen-for-claude@image-gen-for-claude
```

**Claude desktop app:** download this repo as a ZIP, rename it to `image-gen-for-claude.plugin`,
and add it from the Plugins page. Or add the marketplace `nirobnk/claude-image-mcp`.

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

## FAQ

**Can Claude generate images?**
Not on its own. With claude-image-mcp, Claude Desktop and Claude Code can generate and edit
images through ChatGPT image generation on your own computer.

**How do I use ChatGPT image generation without an OpenAI API key?**
Install the Codex CLI, run `codex login` with your ChatGPT account, then install this plugin.
Images are made on your ChatGPT plan, not billed per image through the API.

**Is this a free alternative to the DALL-E / GPT Image API in Claude?**
The tool is free and open source (MIT). Image generation uses your existing ChatGPT
subscription's Codex usage limits, so there is no extra per-image API cost.

**Does it work with Claude Desktop, Claude Code, Cursor or other MCP clients?**
It's a standard stdio MCP server, so it works with Claude Desktop and Claude Code, and with
other MCP clients such as Cursor, Windsurf or VS Code. Point them at `python3 server/server.py`.

**Can I keep the same character across many images?**
Yes. Save a preset with a character reference sheet, then every image uses it as a reference.
This is useful for AI influencer posts, comics, mascots and social media pages.

**Does the ChatGPT Free plan work?**
It depends on whether your plan includes Codex image generation. Paid plans such as Plus and Pro do.

## Use cases

Social media post images, Facebook and Instagram posts, YouTube thumbnails, blog headers,
comic panels with speech bubbles, consistent AI characters, product mockups, posters and
app assets, all made from a chat with Claude.

## Related

[OpenAI Codex CLI](https://github.com/openai/codex) ·
[Model Context Protocol](https://modelcontextprotocol.io) ·
[Claude Code plugins](https://docs.claude.com/en/docs/claude-code/plugins)

## Responsible use

You are responsible for following OpenAI's terms and usage policies. This tool only
runs the official Codex CLI with your own login. Don't share your login or use this
to resell access to your account.

## License

[MIT](LICENSE) © 2026 Buddhika Niroshan Kumarasinghe
