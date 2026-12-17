# Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org).

## What is signed

Only the Windows installer `SplatCaster-<version>-win-x64.exe` and the programs inside it that this repository builds. The installer is built by the GitHub Actions workflow `.github/workflows/instaladores.yml` from a tag of this repository. No file built on a personal computer is signed.

The engines that SplatCaster can install after a click of the user (COLMAP, ffmpeg, Brush) are not part of the installer and are not signed by this project. They come from their official sources, and the app shows their license and size before the download.

## Team

- Committers and reviewers: [MatheusMeM](https://github.com/MatheusMeM)
- Approvers: [MatheusMeM](https://github.com/MatheusMeM)

All team members use multi-factor authentication on GitHub and on SignPath.

## Privacy

SplatCaster does not send data to other computers unless the user asks for it. It downloads an engine only after the user clicks Install and confirms. The Agents page opens Claude Code, a program of the user, in a terminal; what Claude Code sends is ruled by its own terms.
