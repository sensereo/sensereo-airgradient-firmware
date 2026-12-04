# Sensereo AirGradient firmware

- Preserve the upstream license and history. This fork maintains the ESP32-C3 OneOpenAir MQTT TLS adaptation based on upstream tag `3.7.1`.
- Use English commit messages and PR descriptions, without generated-by or co-author attribution. User-facing discussion is Chinese.
- Read `docs/guides/sensereo-build.md` before building. Use the pinned mixed Arduino/ESP-IDF build; the precompiled Arduino-only SDK does not enforce the required certificate date checks.
- Keep credentials, Flash backups, logs, SDK installations and generated firmware outside Git. Local artifacts belong in ignored `.scratch/` or the workspace `_local/` directory.
- Preserve certificate verification, hostname checks and clock gating. Never replace failures with insecure TLS options.
- Source import, builds and tests do not authorize flashing, factory resets, changing device configuration, merging or publishing a release. Follow the current user authorization for those actions.
- Keep the upstream reference checkout under `vendor/` separate from this maintained source. Do not modify unrelated firmware projects.
