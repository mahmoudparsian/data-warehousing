# Downloading Course Files

[← Course home](../README.md) · **Course information**

There are **three ways** to get the course files. Pick the one that suits you:

| # | Route | Best for | Account needed? |
|:-:|---|---|:-:|
| 1 | [**GitHub in your web browser**](#1-github-in-your-web-browser) | Reading slides and notebooks online; grabbing a single file | No |
| 2 | [**Download a ZIP file**](#2-download-a-zip-file--no-git-needed) | One week, ready to run | No |
| 3 | [**GitHub Desktop**](#3-github-desktop--optional) | The whole course on your laptop, updated with one click | Yes (free) |

Routes 2 and 3 give you the same files. Route 2 is all you need; route 3 is
optional.

## 1. GitHub in Your Web Browser

Open the course repository:
**<https://github.com/mahmoudparsian/data-warehousing>**. No account, nothing to install.

- **Read online:** click through the folders. GitHub shows slides (`.md`)
  and `README.md` files as formatted pages, and PDFs in the browser.
- **Download one file:** open the file, then click the **Download raw
  file** button (⤓) at the top right of the file view. A notebook usually
  also needs its data folder, so to *run* notebooks use route 2 or 3.
- **Download everything once:** on the repository page, green **Code**
  button → **Download ZIP**. You get the whole course (large, and no
  automatic updates: download again to get new files).

## 2. Download a ZIP File — No Git Needed

You do **not** need git. Each week of the course is ready as **one ZIP file**: slides, notebooks, data, and — once they are
released in class — that week's labs. Click a link, unzip the file, and you have everything for that week, **including the
data from earlier weeks that its notebooks and labs read** (for example, weeks 7–10 include week 6's pizza-shop data).

### ⬇️ Weeks

| Week | Topic | Download |
|:---:|---|---|
| 0 | Course outline & software setup | [`week00-outline-and-TOC.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/week00-outline-and-TOC.zip) |
| 1 | Foundations of SQL for Analytics | [`week01-Foundations-SQL-for-Analytics.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/week01-Foundations-SQL-for-Analytics.zip) |
| 2 | SQL Analytical Thinking & Exploratory Data Analysis | [`week02-SQL-Analytical-Thinking-and-EDA.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/week02-SQL-Analytical-Thinking-and-EDA.zip) |
| 3 | Classic Data Warehousing & ETL | [`week03-Classic-Data-Warehousing.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/week03-Classic-Data-Warehousing.zip) |
| 4 | Star Schema in Depth & OLAP | [`week04-Star-Schema-and-OLAP.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/week04-Star-Schema-and-OLAP.zip) |
| 5 | Medallion Architecture: Introduction | [`week05-Medallion-Architecture-Introduction.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/week05-Medallion-Architecture-Introduction.zip) |
| 6 | Bronze in Depth & Silver Cleaning | [`week06-Bronze-and-Silver-Cleaning.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/week06-Bronze-and-Silver-Cleaning.zip) |
| 7 | Silver: Conforming & Integrating Sources | [`week07-Silver-Layer-Cleaning-and-Conforming.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/week07-Silver-Layer-Cleaning-and-Conforming.zip) |
| 8 | Gold Layer & Star Schema | [`week08-Gold-Layer-Star-Schema.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/week08-Gold-Layer-Star-Schema.zip) |
| 9 | End-to-End Pipeline, Incremental Processing & Project Workshop | [`week09-End-to-End-Pipeline-and-Project-Workshop.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/week09-End-to-End-Pipeline-and-Project-Workshop.zip) |
| 10 | Final Project & Data Storytelling | [`week10-Final-Project-Data-Storytelling.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/week10-Final-Project-Data-Storytelling.zip) |
| Project | Team project guidelines | [`PROJECT.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/PROJECT.zip) |
| Bonus | *Optional:* LLM + SQL Integration | [`bonus-LLM-SQL-Integration.zip`](https://github.com/mahmoudparsian/data-warehousing/releases/download/weekly-zips/bonus-LLM-SQL-Integration.zip) |

**Labs:** a week's labs are released in class, at the start of the session. About a minute later, that week's ZIP holds them
too (in its `labs/` folder). Download the ZIP again after the release.

### 🗂️ What Is Inside a ZIP File

Each ZIP file holds **one folder**, laid out exactly like the course repository, so every notebook finds its data:

```
week07-Silver-Layer-Cleaning-and-Conforming.zip
└── MSIS-2419-week07-Silver-Layer-Cleaning-and-Conforming/
    └── weeks/
        ├── week07-Silver-Layer-Cleaning-and-Conforming/      ← the week: slides, notebook, labs/
        └── week06-Bronze-and-Silver-Cleaning/
            └── pizza_sales_medallion/data/                   ← week 6 data the labs read
```

Keep the folders exactly as they come out of the ZIP — don't move a notebook out of its folder, or it can't find its data.

### 🍎 On a MacBook

Example: week 7's first lab.

1. Click the link. The file goes to your **Downloads** folder.
2. Double-click the ZIP file. macOS creates the folder `MSIS-2419-week07-Silver-Layer-Cleaning-and-Conforming` next to it.
3. Open **Terminal** and go into the week's `labs/` folder:

   ```bash
   cd ~/Downloads/MSIS-2419-week07-Silver-Layer-Cleaning-and-Conforming/weeks/week07-Silver-Layer-Cleaning-and-Conforming/labs
   ```

4. Open the lab notebook with Marimo:

   ```bash
   marimo edit week_07_lab_01_student.py
   ```

For the week's own notebook, `cd` into the week folder itself (one level up from `labs/`). Each week's `README.md` lists its
notebooks.

### 🪟 On Windows

Example: week 7's first lab.

1. Click the link. The file goes to your **Downloads** folder.
2. Right-click the ZIP file, choose **Extract All…**, then click **Extract**.

   > ⚠️ Do **not** just double-click the ZIP and open the notebooks from there. Windows only shows a preview, and the
   > notebooks cannot find their data. Always **Extract All** first.

3. Windows puts the files in a folder named after the ZIP file, so the path has one extra level. This is normal:

   ```
   Downloads\week07-Silver-Layer-Cleaning-and-Conforming\MSIS-2419-week07-Silver-Layer-Cleaning-and-Conforming\weeks\week07-Silver-Layer-Cleaning-and-Conforming\labs
   ```

4. Open **PowerShell**, go into that folder (`cd` followed by the path above, starting with `$HOME\Downloads\…`), and run:

   ```powershell
   marimo edit week_07_lab_01_student.py
   ```

If `marimo` is "not recognized", see [Week 0: software setup](../weeks/week00-outline-and-TOC/README.md).

### 🔄 Getting Updates

The ZIP files are **rebuilt automatically** about one minute after the course files change (for example, when a week's labs
are released). The link always gives the newest version.

If you download a ZIP again, **first save a copy of any file you changed** (for example your lab notebook) — on a Mac the new
download unzips into a new folder (e.g. `MSIS-2419-week07-… 2`); on Windows **Extract All** may ask to replace files.

When the files were last updated: the
[Releases page](https://github.com/mahmoudparsian/data-warehousing/releases/tag/weekly-zips), line **"Last updated"**.

## 3. GitHub Desktop — Optional

The ZIP files of route 2 are all you need. If you would rather get every update
with one click, you can use the free
[GitHub Desktop](https://desktop.github.com/) app (Mac and Windows).
This is **optional**.

**You need a free GitHub account.** GitHub Desktop asks you to sign in.
You won't upload anything: the account is only used to download the course.

**Once: create your GitHub account (about 5 minutes)**

1. Go to [github.com/signup](https://github.com/signup).
2. Enter your email (your SCU email or a personal one), a password, and a
   **username** (it is public, so a professional one, e.g. `jsmith-dev`).
3. Solve the short puzzle, then type the **code GitHub emails you**.
4. If GitHub asks about a plan, choose **Free**. You can skip the
   personalization questions.
5. If GitHub ever asks you to set up **two-factor authentication**, follow
   its steps (an authenticator app on your phone, or a passkey).

Already have a GitHub account? Use it.

**Once: download the course**

1. Install GitHub Desktop and open it.
2. Click **Sign in to GitHub.com**. Your browser opens: sign in with your
   GitHub account and click **Authorize**, then go back to GitHub Desktop.
   If it asks you to **configure Git** (name and email), keep the values
   it suggests and click **Finish**.
3. **File → Clone repository… → URL** tab, paste
   `https://github.com/mahmoudparsian/data-warehousing`, choose a folder (for
   example `Documents/GitHub`), and click **Clone**.

**Every time: get the newest files (a "pull")**

All in GitHub Desktop, no command line needed:

1. Open GitHub Desktop. At the top left, **Current repository** should
   show the course repository you cloned (if not, click it and choose it).
2. Click **Fetch origin** (top bar). GitHub Desktop checks for new files.
3. If the button now says **Pull origin** (with a number, e.g. "↓ 3"),
   click it. Your folder now has the newest files.
   If the button stays **Fetch origin**, you already have them.

Do this before each class and before you start a lab. To see the files,
click **Repository → Show in Finder** (Mac) or **Show in Explorer**
(Windows).

**Three rules, so updates always work**

1. ⚠️ **Work on a renamed copy, never on the original file.** `marimo edit`
   saves your changes into the notebook file itself, and a changed original
   can block the next pull. Before you start a lab or notebook, duplicate
   the file **in the same folder** (Mac Finder: **File → Duplicate**;
   Windows: copy and paste it) and rename the copy, for example
   `lastname_firstname_<original name>.py` (or the name your lab
   instructions ask for). Then open the copy: `marimo edit lastname_firstname_….py`.
   Same folder, so it still finds its data; a pull never touches your copy.
2. **If a pull is blocked by "changes",** you edited an original file.
   In the **Changes** tab (left), right-click that original file →
   **Discard changes…**, then pull again. Your own renamed copies are
   listed there too — leave them alone; they never block a pull. Avoid
   **Discard all changes**: it would also remove your copies (they go to
   the Trash / Recycle Bin).
3. **You still submit on Camino**, as the lab instructions say, never
   through GitHub.

## ❓ Common Questions

**What are "Source code (zip)" and "Source code (tar.gz)" on the Releases page?** GitHub adds these two files to every release.
They hold the **whole** course repository. Ignore them and download a `week…` ZIP instead.

**Can I download `course_information/`, `resources/`, or everything at once?** Not as these ZIPs. For the whole course, use the
green **Code** button on the [repository page](https://github.com/mahmoudparsian/data-warehousing) → **Download ZIP**.

**I already use git. Do I need these ZIPs?** No — `git pull` gives you the same files.

**A link says "Not Found."** Wait a minute and try again (the files are being replaced); if it still fails, tell the
instructor ([office hours](office_hours.md)).

---

*MSIS-2419 — Business Intelligence and Data Warehousing — Winter 2027*
