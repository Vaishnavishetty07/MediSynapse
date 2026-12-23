# MediSynapse

An AI-assisted multimodal clinical decision support system. It reads a chest X-ray and a free-text symptom history together, marks findings on the film, retrieves supporting evidence for each one, and drafts a report for a clinician to confirm.

Project: *MediSynapse: An AI-Powered Multimodal Clinical Decision Support and Evidence Retrieval System* (NMAM Institute of Technology, Dept. of AI and ML, synopsis 2026).

## Run it

```
pip install -r requirements.txt
python app.py
```

Open http://localhost:8080. Set `PORT=9000` to use another port. The server listens on 127.0.0.1 only; set `HOST=0.0.0.0` to share it on your network, and set `MEDISYNAPSE_HTTPS=1` if you put it behind HTTPS. This runs in fallback mode. For the trained models, see below.

Check the install with `python smoke_test.py` (it uses a throwaway database).

### Accounts

The first start creates a database in `data/` with demo accounts. The sign-in pages show their passwords while they are unchanged.

| Role | Email | Password |
|---|---|---|
| Patient | aisha@medisynapse.demo | Demo-Patient-2026 |
| Doctor | dr.rao@medisynapse.demo | Demo-Doctor-2026 |
| Administrator | admin@medisynapse.demo | Demo-Admin-2026 |

**Change these passwords (Account page) before anyone else can reach the server.** For a clean start without demo data, run `MEDISYNAPSE_SEED=0 python make_admin.py "Your Name" you@example.com` once, then start the app with `MEDISYNAPSE_SEED=0`. New patients register themselves. New doctors ask for access and an administrator approves them under People.

## Roles

- **Patient.** Keeps their own details (allergies, conditions, medicines, emergency contact), uploads an X-ray, and sees the report only after a doctor has signed it. Past X-rays and signed reports are listed with a PDF download.
- **Doctor.** Review queue, patient records with every previous X-ray and report, side-by-side comparison with linked pan and zoom, and the review workspace below.
- **Administrator.** Approves doctors, enables, disables and resets accounts, reads the audit log, and runs the model accuracy page. Administrators see counts and account activity only, never X-rays or reports.

## The review workspace

Open a study from the queue. The film is on the left, the findings on the right.

- **Viewer.** Mouse wheel or pinch to zoom, drag to pan, double-click to magnify, `+` `-` `0` and arrow keys when the film is focused, Fit and 1:1 buttons. Brightness, contrast and invert are adjustable.
- **Heatmap.** Click a finding to see where the model looked. The server sends the raw intensity map and the browser colours it, so the doctor can change the threshold, opacity, colour scheme and outline without waiting.
- **Decisions.** Every shown finding must be marked Agree, Disagree or Edit. Edit changes the condition (including COVID-19, bacterial or viral pneumonia), severity and location. The doctor can also add a finding the AI missed.
- **Only approved findings are reported.** The report contains findings that were agreed, edited or added. Disagreed findings are left out. Signing requires every finding to be decided and a final impression. A signed report is frozen.
- **Confidence for every class.** All conditions the engine assessed are listed with their score. Conditions the engine cannot assess are named as not assessed.
- **References.** Each approved finding links to its source (guideline, review or study). Every card opens the article itself, with DOI or PubMed links where they exist.
- **PDF.** A signed report downloads as a PDF with patient details, the annotated film, findings, confidence for every class, references, the impression and the signature block.

## COVID-19 versus pneumonia

Earlier versions had no COVID class, so a COVID film could only come out as "pneumonia". Now an airspace finding carries a three-way estimate (COVID-19, bacterial, viral), based on the distribution on the film (peripheral and bilateral versus focal lobar) and on the history (loss of smell, exposure, productive cough). With the bundled engine this is a pattern-based estimate and is labelled as one. For a trained three-class model, run `train_multiclass.py` on a labelled COVID dataset and the estimate switches to the model. The doctor always has the last word: Edit the finding to COVID-19 pneumonia.

## How it works

1. **Input.** A chest X-ray (PNG, JPEG, BMP or DICOM), the patient history in free text, and optionally age and sex.
2. **Film reader** (`vision.py`). DenseNet-121 (`torchxrayvision`, weights `densenet121-res224-all`) scores each pathology, and Grad-CAM draws a heatmap and bounding box for it.
3. **History reader** (`symptoms.py`, `clinical_nlp.py`, `embeddings.py`). A biomedical sentence encoder (default `pritamdeka/S-PubMedBert-MS-MARCO`) matches each clause of the history to clinical concepts, so paraphrases such as "struggling to catch my breath" are found. Rules handle negation ("no fever"), duration, age, sex and risk flags such as haemoptysis or a heart-failure pattern.
4. **Fusion** (`fusion.py`). The film score and the history shift are combined in log-odds space. Each finding keeps both parts and the reasons, so the dashboard shows where the number came from. Disagreements between film and history are flagged.
5. **Evidence retrieval** (`rag.py`, `kb.py`). Each finding becomes a query. A curated evidence set is ranked with BM25 plus embedding similarity from the same encoder. With "Search PubMed live" ticked, real PubMed records are added.
6. **Report and platform** (`report.py`, `service.py`, `pdfreport.py`, `api.py`, `static/`). The AI result is stored with the study. The doctor's decisions build the final report, which is saved as JSON and rendered to PDF.

## Trained models and fallbacks

Every trained model is optional. If it is missing, that step falls back to a rule-based version, and the header badge shows which steps use trained models.

| Step | With models installed | Without |
|---|---|---|
| Film reader | DenseNet-121 with Grad-CAM | Rule-based demo engine, tuned only on the bundled synthetic drawings |
| History reader | Biomedical sentence encoder plus rules | Rules and a symptom dictionary |
| Evidence search | BM25 plus embeddings | BM25 only |

Install the models once, with internet:

```
pip install -r requirements-models.txt
python install_models.py
python app.py
```

`install_models.py` downloads the weights and prints which step uses which model. Set `MEDISYNAPSE_TEXT_MODEL` to use a different sentence encoder, and `MEDISYNAPSE_TEXT_THRESHOLD` (default 0.62) to tune how readily the history reader accepts a paraphrase.

## What has and has not been verified

- **Verified:** the rule-based path end to end, sign-in and role separation, the review and signing flow (including that rejected findings never reach the report), the PDF, the viewer in a real browser, and the language-model wiring using a stand-in encoder in `smoke_test.py`.
- **References.** Each link in `kb.py` was taken from a search result or a DOI. A few were not opened one by one. Click through the ones you plan to cite before relying on them.
- **Not verified:** the DenseNet-121 and PubMedBERT paths with real weights. They were written in a sandbox with no PyTorch and no internet. Expect to debug them on first run, and calibrate the 0.62 threshold on real notes.
- **Not built:** the LSTM decoder with visual attention from the synopsis. Findings are turned into sentences by templates. No LLM writes any text.
- **The demo image engine is not a trained model.** On real radiographs its output has no clinical meaning.
- **Nothing here is a diagnosis.** A clinician must confirm every finding.

## Importing the Indiana University chest X-ray collection (Hugging Face)

```
pip install datasets
huggingface-cli login
python import_iu_cxr.py --inspect       # check the column names first
python import_iu_cxr.py --limit 100     # saves ./iu_cxr/*.png and iu_cxr/labels.csv
python metrics.py --images iu_cxr --labels iu_cxr/labels.csv
```

The importer saves each image as a grayscale PNG, builds a `labels.csv` from the report text, and copies the exam indication into a `symptoms` column so the full film-plus-history pipeline runs.

The labels are weak. They come from keyword matching with negation on the report, not from a radiologist reading the image, so report the result as agreement with report-derived labels. The column names were not checked against the real dataset. If `--inspect` shows names the importer did not pick up, pass `--image-col`, `--text-cols` and `--indication-col`. The collection may include lateral views as well as frontal ones, and the app expects frontal films.

## Evaluation

`evaluate.py` implements BLEU-4, IoBB and a correct-sentence percentage, the metrics named in the synopsis. Feed it a JSONL of reference/generated text and ground-truth/predicted boxes from a trained engine on a held-out set.

## Train on the Kaggle pneumonia dataset

```
pip install -r requirements-models.txt
python train_pneumonia.py path/to/chest_xray --limit 100   # quick check first: 100 images per class, 1 epoch
python train_pneumonia.py path/to/chest_xray               # full run
```

The script fine-tunes DenseNet-121, cuts a validation set from the train folder by patient (the dataset's own val folder has only 16 images), weights the loss for the class imbalance, picks the decision threshold on validation data, scores the test folder once at the end, and saves `models/pneumonia_densenet121.pt` plus `models/pneumonia_training_report.json`. Restart the app and it uses those weights automatically. The header badge shows the fine-tuned model, and the film reader reports pneumonia only.

To measure it on films it has not seen, build a test set from the dataset's `test` folder and run the Metrics page or `metrics.py`:

```
python make_subset.py path/to/chest_xray/test --per-class 100
python metrics.py --images subset --labels subset/labels.csv
```

Limits: the data is pediatric (ages 1 to 5) and only labels NORMAL or PNEUMONIA, so the model will not transfer reliably to adult films and cannot report anything else. The training script and the fine-tuned engine were written without PyTorch or the dataset available. Only the data-split and metric helpers were tested, so expect to debug the first run.

## Model accuracy page and heatmaps

Sign in as an administrator and open **Model accuracy** to run accuracy, precision, recall and F1. Choose synthetic drawings, or a folder inside the project that holds images and a `labels.csv`. The page shows pooled scores, a table per finding with true and false positives and negatives, and a gallery of heatmap overlays. Cases where the result differs from the truth are shown first.

The same code runs from the terminal:

```
python metrics.py --demo 100 --heatmaps heatmaps
python metrics.py --images iu_cxr --labels iu_cxr/labels.csv --heatmaps heatmaps
```

## Accuracy, precision, recall, F1

`metrics.py` scores the findings per pathology and overall.

```
python metrics.py --images path/to/images --labels labels.csv   # real, radiologist-labelled data
python metrics.py --demo 200                                     # self-test on synthetic drawings only
```

The demo run is not real accuracy, because the demo engine was tuned on those drawings. Run the real mode with a trained engine on a held-out set. The labels.csv format is in the script header.

## Layout

```
app.py                 app factory, demo-account hint, accuracy endpoint
medisynapse/auth.py    sign-in, registration, sessions, CSRF, role checks
medisynapse/api.py     patient, doctor, admin and study endpoints
medisynapse/service.py patient and study logic, review validation, report assembly, signing
medisynapse/pdfreport.py  PDF of a signed report (reportlab)
medisynapse/db.py      SQLite schema and helpers (data/medisynapse.db)
medisynapse/seed.py    demo accounts and example studies
medisynapse/           vision, differential, symptoms, clinical_nlp, embeddings, fusion, rag, kb, report, pipeline, models, phantom
static/                index.html, css/style.css, js/ (ES modules: main, api, ui, viewer, views/*). No build step.
smoke_test.py          end-to-end checks on a throwaway database
evaluate.py, metrics.py, medisynapse/evaluation.py   BLEU, IoBB, accuracy, precision, recall, F1
install_models.py      downloads and checks the trained models
train_pneumonia.py     fine-tunes DenseNet-121 on the Kaggle pneumonia dataset
train_multiclass.py    trains the COVID / bacterial / viral / normal head
import_iu_cxr.py       imports the Indiana University chest X-ray collection from Hugging Face
make_subset.py         builds a small labelled test set from the Kaggle pneumonia folders
data/                  database, uploaded films, secret key (keep private, back up)
```

Security notes: passwords are hashed, sessions use a signed cookie with a key stored in `data/secret_key`, every change needs a CSRF header, sign-in is rate limited, and every sign-in, record opened, report signed and account change is written to the audit log. Studies and films are stored unencrypted on disk, so protect the machine and `data/`. This is a student project, not a certified medical device.

API: `/api/auth/*`, `/api/patient/*`, `/api/doctor/*`, `/api/admin/*`, `/api/studies/<id>` (+ `/image.png`, `/draft`, `/preview`, `/finalize`, `/report.pdf`), `/api/parse-symptoms`, `/api/samples`, `/api/status`, `/api/evaluate`.

## Method references (from the synopsis)

1. I. Rodin, I. Fedulova, A. Shelmanov, D. V. Dylov, "Multitask and Multimodal Neural Network Model for Interpretable Analysis of X-ray Images," IEEE BIBM 2019, pp. 1601-1604.
2. Z. Hammane, F.-E. Ben-Bouazza, A. Fennan, "SelfRewardRAG: Enhancing Medical Reasoning with Retrieval-Augmented Generation and Self-Evaluation in Large Language Models," ISCV 2024.
