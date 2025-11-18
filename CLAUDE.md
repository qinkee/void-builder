# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

This is void-builder, a fork of VSCodium used to build the Void editor. It leverages VSCodium's build pipeline to create Void distributions with telemetry removed and custom branding applied.

**Important**: The actual VS Code source is cloned from `qinkee/ShadanAI-Workbench` (not `voideditor/void`) into the `vscode/` directory during the build process. This repository contains the build scripts, patches, and GitHub Actions workflows that transform that source into Void.

## Key Commands

### Building Void
```bash
# Full build (will clone vscode source automatically)
./build.sh

# The build process:
# 1. get_repo.sh - Clones qinkee/ShadanAI-Workbench into vscode/
# 2. prepare_vscode.sh - Applies patches from patches/ directory
# 3. build.sh - Compiles the patched source with optional Roo-Code integration
```

### Version Management
```bash
# Update version across all files (void-version.json and package.json)
./sync_version.sh 1.99.9

# Check current version
cat void-version.json | jq -r '.version'

# Version is read from void-version.json (primary source)
# Can be overridden via VOID_RELEASE env var in GitHub Actions
```

### Roo-Code Integration
```bash
# Roo-Code is enabled by default via INCLUDE_ROO_CODE=yes
# Fetch Roo-Code (requires GitHub token)
export ROO_CODE_TOKEN="your-github-pat"
export ROO_CODE_REPO="https://github.com/qinkee/Roo-Code.git"  # Default repo
./get_roo_code.sh

# Copy pre-built Roo-Code to VSCode extensions directory
./build_roo_code.sh

# Roo-Code is expected to have pre-built files in:
# - src/dist/extension.js
# - src/webview-ui/build/
```

### Docker Testing
```bash
# Build and run Void in a Docker container with VNC access
cd docker-test
docker build -t void-desktop-test .
docker run -d -p 5901:5901 -p 6080:6080 -p 2222:22 \
  -e VNC_PASSWORD="your-password" \
  -e VOID_SK_TOKEN="your-token" \
  --name void-desktop void-desktop-test

# Access via web browser: http://localhost:6080/vnc.html
# Or VNC client: localhost:5901
```

### Testing & Verification
```bash
# Verify patches apply cleanly
./check_tags.sh

# Check if branding patch needs to be applied
grep -q "Void" vscode/src/vs/workbench/contrib/workspace/browser/workspace.contribution.ts
```

## Architecture & Structure

### Build Pipeline Flow
1. **get_repo.sh** - Clones `qinkee/ShadanAI-Workbench` (VS Code fork) into `vscode/` directory
   - Uses authenticated clone if `GITHUB_TOKEN` is available
   - Supports checking out specific commits via `VOID_COMMIT` env var
   - Version can be overridden via `VOID_RELEASE` (defaults to package.json version)
   - Exports: `MS_TAG`, `MS_COMMIT`, `RELEASE_VERSION`, `VOID_VERSION`

2. **prepare_vscode.sh** - Applies patches and configures product
   - Applies patches from `patches/*.patch` (skips brand.patch if already applied)
   - Applies OS-specific patches from `patches/${OS_NAME}/*.patch`
   - Modifies `product.json` with Void branding and update URLs
   - Configures auto-update to point to `voideditor/versions` and `voideditor/binaries`
   - Runs `undo_telemetry.sh` to remove telemetry

3. **build.sh** - Main build orchestrator
   - Sets `NODE_OPTIONS=--max-old-space-size=8192` for large builds
   - Skips monaco-compile-check and valid-layers-check (commented out by Void)
   - Compiles: `buildreact`, `compile-build-without-mangling`, `compile-extension-media`
   - **Roo-Code integration** (if `INCLUDE_ROO_CODE=yes` or `BUILD_ROO_CODE=yes`):
     - Fetches Roo-Code if not present
     - Copies pre-built files to `vscode/.build/extensions/roo-cline`
     - Backs up before `compile-extensions-build`, restores after
     - Ensures Roo-Code is in `out-vscode-min/extensions/` after minify
   - Runs `minify-vscode` and platform-specific packaging
   - Platform builds: `vscode-darwin-${VSCODE_ARCH}-min-ci`, `vscode-win32-${VSCODE_ARCH}-min-ci`, etc.
   - Windows builds copy `app-update.yml` to resources directory for electron-updater

4. **GitHub Actions** - Automated builds for all platforms
   - Workflows: `stable-macos.yml`, `stable-windows.yml`, `stable-linux.yml`
   - Uploads to `${{ github.repository_owner }}/binaries` (not current repo)
   - Updates version file in `${{ github.repository_owner }}/versions`
   - Uses secrets: `STRONGER_GITHUB_TOKEN`, `ROO_CODE_TOKEN`, `ROO_CODE_REPO`, certificates

### Key Directories
- `patches/` - VS Code modifications applied during prepare_vscode.sh
  - `brand.patch` - Main branding changes (VS Code → Void)
  - `disable-cloud.patch`, `disable-signature-verification.patch` - Feature removals
  - `version-0-release.patch`, `version-1-update.patch` - Version handling
  - OS-specific patches in subdirectories
- `build/` - Platform-specific packaging scripts
  - `build/windows/` - Windows installers, MSI, app-update.yml
  - `build/linux/` - AppImage, deb, rpm packaging
  - `build/alpine/` - Alpine Linux builds
- `.github/workflows/` - CI/CD pipeline definitions
- `vscode/` - VS Code source (created by get_repo.sh, not checked in)
- `roo-code/` - Roo-Code extension source (fetched by get_roo_code.sh)
- `docker-test/` - Docker container for testing Void with VNC

### Important Environment Variables
- `INCLUDE_ROO_CODE` - Enable Roo-Code integration (default: `yes` in workflows)
- `BUILD_ROO_CODE` - Force Roo-Code build even if not normally included
- `VSCODE_ARCH` - Target architecture (`x64`, `arm64`)
- `OS_NAME` - Target OS (`osx`, `windows`, `linux`)
- `MS_COMMIT` - VS Code commit/branch being built
- `RELEASE_VERSION` - Final version number for the release
- `VOID_VERSION` - Void-specific version (same as RELEASE_VERSION)
- `VOID_COMMIT` - Specific commit to checkout from ShadanAI-Workbench
- `VOID_RELEASE` - Override version (e.g., via GitHub Actions input)
- `ROO_CODE_TOKEN` - GitHub PAT for accessing private Roo-Code repo
- `ROO_CODE_REPO` - Roo-Code repository URL (default: qinkee/Roo-Code.git)
- `ROO_CODE_BRANCH` - Branch to fetch (default: master)
- `GITHUB_TOKEN` - Used for authenticated clones and releases
- `ASSETS_REPOSITORY` - Where binaries are uploaded (`${{ github.repository_owner }}/binaries`)
- `VERSIONS_REPOSITORY` - Where version info is stored (`${{ github.repository_owner }}/versions`)

### Patch System
Patches in `patches/` directory modify VS Code to:
- Remove telemetry and tracking (via `undo_telemetry.sh`)
- Replace VS Code branding with Void (brand.patch)
- Update auto-update URLs to point to Void infrastructure
- Disable Microsoft cloud services (disable-cloud.patch)
- Configure update cache path (update-cache-path.patch)
- Handle version numbering (version-0-release.patch, version-1-update.patch)

Key patches:
- `brand.patch` - Main branding changes (skipped if already applied)
- `disable-telemetry.patch` - Remove telemetry
- `add-remote-url.patch` - Update remote server URLs
- `use-github-pat.patch` - Use GitHub PAT for authentication
- `ext-from-gh.patch` - Extension installation from GitHub

**Patch application**: `prepare_vscode.sh` checks if branding is already applied by grepping for "Void" in workspace.contribution.ts to avoid re-applying brand.patch.

### Version Management
Version is maintained in multiple places and has a priority order:
1. **Primary source**: `void-version.json` (format: `{"version": "1.99.8"}`)
2. **Override**: `VOID_RELEASE` env var (GitHub Actions input)
3. **Fallback**: `package.json` in ShadanAI-Workbench clone
4. **Sync script**: `sync_version.sh` updates void-version.json and ../void/package.json

Version format must be semver: `major.minor.patch` (e.g., `1.99.8`)

Build artifacts use this version for:
- GitHub releases in `binaries` repo
- Update checks via `versions` repo
- Product version in compiled application

### Roo-Code Integration
Roo-Code is integrated as a built-in extension:
1. **Fetch**: `get_roo_code.sh` clones from private repo (default: qinkee/Roo-Code.git, master branch)
   - Requires `ROO_CODE_TOKEN` for private access
   - Clones with `--depth 1` for efficiency
2. **Build**: `build_roo_code.sh` expects pre-built files (not built from source)
   - Requires: `src/dist/extension.js`, `src/webview-ui/build/`
   - Copies to `vscode/.build/extensions/roo-cline`
   - Cleans up dev files (node_modules, __tests__, __mocks__)
   - Removes workspace protocol dependencies from package.json
3. **Integration**: build.sh backs up and restores Roo-Code around compile steps
   - Before `compile-extensions-build`: backs up to `../roo-cline-backup`
   - After `compile-extensions-build`: restores from backup
   - After `minify-vscode`: copies to `out-vscode-min/extensions/`
4. **Final location**: Packaged as built-in extension in final Void distribution

**Critical**: Roo-Code must be pre-built in the repository. The build process only copies files, it does not compile them.

## Development Notes

### Identifying Void-Specific Changes
All Void-specific modifications are marked with case-sensitive keywords:
- Search for `"Void"` to find code comments and branding changes
- Search for `"voideditor"` to find URLs and repository references
- These markers are critical for rebasing onto newer VSCodium/VS Code versions

### Rebasing Strategy
When updating to newer VS Code or VSCodium versions:
1. Copy the new vscode/ or vscodium/ repository
2. Search for `"Void"` (case-sensitive) to identify all changes to re-apply
3. Manually update images and assets that aren't marked with comments
4. Ensure the vscode and vscodium versions align
5. Test that patches apply cleanly with `./check_tags.sh`

**Important**: The base VS Code fork is `qinkee/ShadanAI-Workbench`, not the official Microsoft VS Code repo.

### Build Process Quirks
- `monaco-compile-check` and `valid-layers-check` are skipped (commented out) due to failures with patches
- Windows builds require special handling for code signing and app-update.yml
- `brand.patch` is conditionally applied - skipped if branding already exists
- Node memory is increased to 8GB (`--max-old-space-size=8192`)
- Roo-Code backup/restore is necessary because `compile-extensions-build` may overwrite it

### Docker Container Notes
The `docker-test/` directory contains a full desktop environment for testing:
- Based on Ubuntu 22.04 with XFCE4 desktop
- Includes VNC server (port 5901) and noVNC web interface (port 6080)
- SSH access on port 22
- Void runs with `--password-store=basic --disable-gpu` (not production-safe)
- Includes Claude Code and Happy pre-installed
- Environment variables for Anthropic API configured for Moonshot
- Pre-installs latest Void from qinkee/binaries releases

### Multi-Repository Architecture
This repository is part of a 3-repo system:
1. **void-builder** (this repo) - Build scripts, patches, and GitHub Actions
2. **binaries** repo - Stores compiled .dmg, .deb, .exe files as GitHub releases
3. **versions** repo - Stores version metadata for auto-update checks

Releases flow: void-builder → binaries (assets) → versions (metadata)

### Common Workflows

#### Triggering a Build
GitHub Actions can be triggered by:
- Push to master (except .md files)
- Manual workflow dispatch with inputs:
  - `force_version` - Force update version file
  - `generate_assets` - Generate release assets
  - `checkout_pr` - Build from a PR
  - `void_commit` - Build specific commit
  - `void_release` - Use custom version number

#### Adding a New Patch
1. Make changes to `vscode/` directory
2. Create patch: `cd vscode && git diff > ../patches/my-new-patch.patch`
3. Test application: `./prepare_vscode.sh`
4. Add to version control and test full build

#### Updating Roo-Code Version
1. Update `ROO_CODE_VERSION` in GitHub Actions workflow variables
2. Or modify `roo-code-version.json`: `{"version": "v3.25.11", "repo": "https://github.com/qinkee/Roo-Code.git"}`
3. Ensure the Roo-Code repo has pre-built dist files at the specified version

### Secrets Required
GitHub repository secrets needed for builds:
- `STRONGER_GITHUB_TOKEN` - Enhanced permissions for releases
- `ROO_CODE_TOKEN` - Access to private Roo-Code repository
- `ROO_CODE_REPO` - Optional override for Roo-Code repo URL
- `CERTIFICATE_OSX_*` - macOS code signing certificates (5 secrets)
- `ROO_CODE_VERSION` - Can be set as a variable (defaults to v3.25.11)

### Related Repositories
- **Source**: `qinkee/ShadanAI-Workbench` - The VS Code fork being built
- **Roo-Code**: `qinkee/Roo-Code` - Private extension repository
- **Binaries**: `${{ github.repository_owner }}/binaries` - Release artifacts
- **Versions**: `${{ github.repository_owner }}/versions` - Update metadata
