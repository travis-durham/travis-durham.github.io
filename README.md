# Travis Durham Architect — Portfolio Website

Minimal grayscale architecture portfolio for **Travis Durham Architect** (`travisdurham.com`), hosted on GitHub Pages with Google Drive as the single source of truth for photos and project captions.

## Local Preview

```bash
python3 scripts/build.py
python3 -m http.server 8000
```

Then open `http://localhost:8000`.

---

## Managing Photos (Google Drive Single Source of Truth)

**Portfolio Google Drive folder:** `https://drive.google.com/drive/folders/1h_PLsAaABf-eD3_dK8Dm3MY1Y9VHM1V9`

1. Upload the project folders from `content/photos/` into that Google Drive folder (this seeds the initial 31 images across 10 projects).
2. Going forward, Travis can manage the entire website from Google Drive:
   - **Add a project:** Create a folder (e.g., `New Project`), drop in `.jpg`/`.png`/`.heic` photos, and add a `project.txt` file (or a Google Doc named `project`) with:
     ```text
     Building: Project Name
     Credit: Travis Durham Architect
     Year: 2027
     ```
     (For projects at another firm, set `Credit: RWA – Travis Durham, Project Architect`.)
   - **Or drop a single photo** straight into the root Drive folder named:
     `Building Name - Travis Durham Architect - 2027.jpg` (or `Building Name - 2027.jpg`).
   - **Remove a photo or project:** Delete it from the Drive folder.
3. **One-time GitHub Secret setup:**
   - In Google Cloud Console, create a free **API Key** restricted to the **Google Drive API**.
   - In GitHub repo **Settings → Secrets and variables → Actions**, add:
     - `GDRIVE_API_KEY` — your Google Drive API key
     - *(Optional)* `GDRIVE_FOLDER_ID` — already defaults to `1h_PLsAaABf-eD3_dK8Dm3MY1Y9VHM1V9`
4. GitHub Actions automatically syncs Google Drive, optimizes images, and deploys daily at 6:00 AM CT — or immediately via **Actions → Build and Deploy Portfolio → Run workflow**.
   *(Safety guard: if `GDRIVE_API_KEY` isn't set yet or the Drive folder is empty, the build safely falls back to the copies in `content/photos/` so the live site never goes blank.)*

### Editing Contact Info
Edit `site.json` to update the office address, phone, fax, or email (`tdurham@travisdurham.com`).

---

## GoDaddy DNS & GitHub Pages (`travisdurham.com`)

- **4 `A` records** for `@`: `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153`
- **1 `CNAME` record** for `www`: `travis-durham.github.io`
- In GitHub repo **Settings → Pages**:
  - **Source:** **GitHub Actions**
  - **Custom domain:** `travisdurham.com`
  - Check **Enforce HTTPS** once verified.
