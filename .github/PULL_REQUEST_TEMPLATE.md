## Summary

Describe the changes in this pull request and link any related issues.

## Checklist

- [ ] Tested locally with `python3 plugin/tests/test_safety.py`
- [ ] Validated plugin with `omarchy plugin validate ./plugin` (if QML/manifest changed)
- [ ] All new UI strings added to `plugin/i18n/en.json` and kept in sync across locale files
- [ ] No raw `Text {}` elements introduced in QML (uses `PlainText` + `Model.neutralizeMarkup` for tooltips)
- [ ] No personal data, device serials, API keys, or local config files committed
