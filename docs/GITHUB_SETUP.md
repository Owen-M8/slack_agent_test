# GitHub Repository Setup

How to push this project to your own GitHub repository.

## Step 1: Create a New Repository on GitHub

1. Go to [github.com/new](https://github.com/new)
2. Name it (e.g., `slack-agent-platform`)
3. Set it to **Private** (recommended — your `.env` is gitignored but better safe)
4. Do NOT initialize with README, .gitignore, or license (we already have them)
5. Click **Create repository**

## Step 2: Initialize and Push

From the project directory:

```bash
cd slack-agent-platform

# Initialize git
git init
git add .
git commit -m "Initial commit: multi-agent Slack platform with LangGraph"

# Connect to your remote
git remote add origin https://github.com/YOUR_USERNAME/slack-agent-platform.git

# Push
git branch -M main
git push -u origin main
```

## Step 3: Verify

1. Refresh your GitHub repo page — you should see all the files
2. Confirm `.env` is NOT in the repo (only `.env.example` should be)
3. Check that `__pycache__/` and `.venv/` are not in the repo

## Setting Up for Collaboration

If you want others to contribute:

### Branch Protection (Optional)

1. Go to **Settings → Branches → Add rule**
2. Branch name pattern: `main`
3. Enable:
   - Require pull request reviews before merging
   - Require status checks to pass (once you add CI)

### GitHub Actions CI (Optional)

The project includes a starter workflow at `.github/workflows/ci.yml`. To enable it:

1. Push the code (the workflow file is already there)
2. Go to **Actions** tab in your repo
3. GitHub will detect the workflow automatically

The CI workflow runs:
- Linting (basic Python syntax check)
- Tests (`pytest tests/ -v`)
- Config validation (YAML files parse correctly)

### Secrets for CI

If your tests need API keys (they don't by default — tests mock the model):

1. Go to **Settings → Secrets and variables → Actions**
2. Add secrets like `OPENAI_API_KEY` if needed for integration tests
3. Reference them in the workflow with `${{ secrets.OPENAI_API_KEY }}`

## Repository Structure After Push

```
slack-agent-platform/
├── .github/
│   └── workflows/
│       └── ci.yml              ← GitHub Actions workflow
├── src/                        ← All source code
├── tests/                      ← Test suite
├── docs/                       ← Documentation
├── .env.example                ← Template (safe to commit)
├── .gitignore                  ← Keeps secrets and build artifacts out
├── README.md                   ← Project overview
└── requirements.txt            ← Python dependencies
```

## Development Workflow

Suggested workflow once the repo is set up:

```bash
# Create a feature branch
git checkout -b feature/add-analyst-agent

# Make changes...

# Test locally
python -m src.main --dry-run
pytest tests/ -v

# Commit and push
git add .
git commit -m "Add analyst agent with structured reasoning"
git push origin feature/add-analyst-agent

# Open a PR on GitHub for review
```
