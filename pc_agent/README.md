# JarvisOS PC Agent (desktop service)

A standalone program you run on your Windows PC. It is controlled from Telegram and
is deliberately separate from the JarvisOS backend so it needs no inbound network
port and keeps PC control isolated.

## Security model
- **Chat ID whitelist**: only `allowed_chat_ids` in the config are obeyed; everything
  else is rejected and logged.
- **Command whitelist only**: messages map to a fixed intent set (file search/send,
  screenshot, cpu, ram, gpu, disk, open approved app). No free-form commands.
- **No arbitrary shell**: there is no `eval`, `os.system`, or `shell=True` anywhere.
  "open app" launches only executables listed in `allowed_apps`.
- **File access is sandboxed** to `search_roots`; path traversal is blocked.
- **Token rotation**: the config file is re-read on every poll. To rotate, replace
  the bot token in the config; no restart needed.

## Setup
1. Create a SECOND Telegram bot with @BotFather (do not reuse the Jarvis bot; two
   programs cannot poll the same bot). Copy its token.
2. Get your chat ID (message the new bot, then open
   `https://api.telegram.org/bot<TOKEN>/getUpdates`).
3. Copy the config template and fill it in:
   ```
   copy pc_agent_config.example.json pc_agent_config.json
   ```
   Set `bot_token`, your `allowed_chat_ids`, the folders in `search_roots`, and the
   `allowed_apps` you want to permit.
4. Install dependencies and run:
   ```
   pip install -r requirements.txt
   python agent.py
   ```

## Commands (from Telegram)
- `send me Digital Electronics notes` - finds and sends the file
- `find UAV` - lists matching files
- `screenshot` - sends a screenshot
- `cpu` / `ram` / `disk` / `gpu` - system status
- `open chrome` - opens an approved app

## Tests
```
python -m pytest tests/ -q
```
Covers the chat-ID whitelist, path-traversal protection, and command parsing.

## Notes
- GPU status uses NVIDIA's library; on Intel integrated graphics it reports that no
  NVIDIA GPU is present (expected on this laptop).
- Keep `pc_agent_config.json` private; it contains your bot token.
