# Release Checklist

## Build and signing

- [ ] Version number bumped
- [ ] `venv` locked and reproducible
- [ ] PyInstaller build succeeds from a clean checkout
- [ ] FFmpeg/ffprobe bundled or documented
- [ ] FFmpeg licensing decision recorded
- [ ] Installer compiles
- [ ] Executable and installer signed
- [ ] Windows SmartScreen checked
- [ ] Uninstall removes shortcuts but preserves user projects

## Legal

- [ ] EULA reviewed by counsel
- [ ] Privacy policy reviewed and published
- [ ] Third-party notices included
- [ ] Qt/PySide6 LGPL obligations met
- [ ] Voice/model licenses audited
- [ ] Support contact published

## Automated QA

- [ ] Full repository pytest suite passes
- [ ] Editor suite passes
- [ ] Render tests pass on a clean machine
- [ ] No API keys or secrets in project JSON/logs
- [ ] Installer upgrade and uninstall tested

## Manual QA

- [ ] Import video/comic project
- [ ] Assemble editor opens
- [ ] Timeline drag, trim, split, ripple delete
- [ ] Multi-select group move
- [ ] Track resize/reorder
- [ ] Caption edit and style
- [ ] Audio volume/keyframes
- [ ] Composite preview
- [ ] Export at 720p and 1080p
- [ ] Export with overlays/captions/audio
- [ ] Long chapter performance test
- [ ] Crash recovery/autosave restore

## Support

- [ ] User guide
- [ ] Keyboard shortcut reference
- [ ] Troubleshooting/FAQ
- [ ] Log collection instructions
- [ ] Update/rollback procedure
