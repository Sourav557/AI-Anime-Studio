# Security Policy

## Supported versions

```text
1.1.x    supported during the trusted beta
< 1.1    not supported
```

## Reporting a vulnerability

Do not open a public issue for a security problem.

```text
[SECURITY CONTACT EMAIL]
```

Include:

```text
Affected version and build hash
Windows version
Steps to reproduce
Whether media, credentials or project data are exposed
A crash report or support bundle, with secrets removed
```

## Scope

In scope:

```text
Installer and update verification
Credential storage
Project file parsing
Media/FFmpeg command construction
Crash report and support bundle contents
```

Out of scope:

```text
Vulnerabilities in third-party AI providers
User-supplied media with malicious content outside the parser
Machines already compromised by malware
```

## Secret handling

API keys are intended to be stored in the OS credential store and stripped from
project JSON and settings history. If you find a key in a project, log, crash
report or support bundle, treat it as exposed and rotate it immediately.

## Release signing

Current builds are signed with a self-signed development certificate. This does
not provide public publisher identity. Public CA signing is a release blocker.
