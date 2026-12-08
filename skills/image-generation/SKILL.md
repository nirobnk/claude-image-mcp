---
name: image-generation
description: This skill should be used whenever the user asks to generate, create, make, draw or edit an image, post image, thumbnail, poster or character picture. It routes the work to the image-gen-for-claude tools (ChatGPT plan, no API cost) in the cheapest way.
---

# ChatGPT image generation (low Claude usage)

Use the image-gen-for-claude tools for every image request. ChatGPT does the creative work on the user's ChatGPT plan, so keep Claude's part small:

1. Load the tools with one ToolSearch: `image-gen-for-claude generate_image`.
2. If a saved character or style fits, use `preset` (call `list_presets` only if unsure).
3. Call `generate_image` once with:
   - `brief`: one or two sentences, scene and mood only. ChatGPT expands it. Do not write a long prompt and do not repeat preset details.
   - `text`: exact words for any speech bubble or caption.
   - `count`: 2-4 if the user wants options. One call is cheaper than several.
4. If it says "Still generating", call `check_image` once with the job_id.
5. The images open on the user's computer automatically. Reply with one short line and the file path(s). Do not download, stage, send or view the image unless the user asks.

New recurring character or style: call `save_preset` once (name, character, style, aspect_ratio, reference image paths on the computer). After that, use only `preset` + `brief`.

Zero-Claude option for the user: `python3 <plugin>/server/server.py "brief" -p farmer -t "text" -n 2` in Terminal.
