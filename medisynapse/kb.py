"""Curated evidence base used by the retrieval module.

Every entry is a short paraphrase of a published source, never a quotation, and
every entry carries a direct link to that source (publisher page, DOI, PubMed
record or PubMed Central full text). Nothing here is a substitute for reading
the source itself.

Fields
  url      the primary link the "Open source" button follows
  links    optional extra links [{label, url}] (PubMed record, DOI, full text)
  doi/pmid identifiers, when the source has them
  kind     guideline | review | primary | reference (what sort of source it is)
  tags     finding keys the entry is relevant to. Besides the finding keys
           (pneumonia, consolidation, effusion, edema, cardiomegaly, nodule, mass,
           pneumothorax) the airspace differential uses covid19, bacterial, viral.
"""


def _doi(d):
    return "https://doi.org/" + d


def _pm(i):
    return f"https://pubmed.ncbi.nlm.nih.gov/{i}/"


KB = [
    # ---------------------------------------------------------------- pneumonia
    {
        "id": "cap-ats-idsa-2019", "kind": "guideline",
        "tags": ["pneumonia", "consolidation", "bacterial"],
        "title": "Diagnosis and treatment of adults with community-acquired pneumonia",
        "source": "ATS/IDSA guideline, Metlay et al.", "venue": "Am J Respir Crit Care Med 2019;200(7):e45-e67",
        "doi": "10.1164/rccm.201908-1581ST", "pmid": "31573350",
        "url": _doi("10.1164/rccm.201908-1581ST"),
        "links": [{"label": "PubMed record", "url": _pm("31573350")}],
        "summary": "Pneumonia is diagnosed from a new infiltrate on chest imaging together with a compatible clinical picture "
                   "of cough, fever, sputum or breathlessness. The guideline favours the Pneumonia Severity Index over CURB-65 "
                   "for deciding between outpatient and inpatient care, and advises cultures in severe disease or when "
                   "resistant organisms are a risk.",
        "keywords": "pneumonia infiltrate consolidation fever cough sputum severity admission antibiotics cultures bacterial lobar",
    },
    {
        "id": "cap-bts-2009", "kind": "guideline",
        "tags": ["pneumonia", "consolidation", "bacterial"],
        "title": "BTS guidelines for the management of community acquired pneumonia in adults",
        "source": "British Thoracic Society, Lim et al.", "venue": "Thorax 2009;64(Suppl 3):iii1-iii55",
        "doi": "10.1136/thx.2009.121434", "pmid": "19783532",
        "url": _doi("10.1136/thx.2009.121434"),
        "links": [{"label": "PubMed record", "url": _pm("19783532")}],
        "summary": "Uses the CURB-65 score (confusion, urea, respiratory rate, blood pressure, age 65 or over) to stratify "
                   "severity and choose the care setting. Recommends a repeat chest radiograph about six weeks after "
                   "treatment for patients with persisting symptoms or a higher risk of underlying malignancy, such as "
                   "smokers and people over 50.",
        "keywords": "curb-65 severity follow-up radiograph six weeks malignancy smoker persistent consolidation",
    },
    {
        "id": "cap-followup-2019", "kind": "guideline",
        "tags": ["pneumonia", "consolidation"],
        "title": "Follow-up imaging after community-acquired pneumonia (ATS/IDSA 2019)",
        "source": "ATS/IDSA guideline, Metlay et al.", "venue": "Am J Respir Crit Care Med 2019;200(7):e45-e67",
        "doi": "10.1164/rccm.201908-1581ST", "pmid": "31573350",
        "url": _doi("10.1164/rccm.201908-1581ST"),
        "links": [{"label": "PubMed record", "url": _pm("31573350")}],
        "summary": "Routine repeat chest imaging is not advised for patients whose symptoms resolve within five to seven days. "
                   "Radiographic clearing lags behind clinical recovery, so an opacity that is still visible early on does "
                   "not by itself mean treatment has failed.",
        "keywords": "follow-up imaging resolution lag repeat radiograph symptoms resolved",
    },
    {
        "id": "air-bronchogram-limits", "kind": "review",
        "tags": ["consolidation", "pneumonia", "mass"],
        "title": "Imaging the chest: the chest radiograph (air bronchograms and airspace disease)",
        "source": "Textbook chapter, via PubMed Central", "venue": "PMC8139021",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8139021/",
        "summary": "Air bronchograms show that the air spaces are filled, but they do not say with what. Pus, oedema fluid, "
                   "blood and aspirated material look the same on a radiograph, so an air bronchogram is not specific for "
                   "infection. The history, the distribution and the response to treatment decide the cause.",
        "keywords": "consolidation air bronchogram alveolar airspace infiltrate aspiration haemorrhage oedema not specific infection",
    },
    {
        "id": "self-2013", "kind": "primary",
        "tags": ["pneumonia", "pneumothorax", "nodule", "edema", "consolidation"],
        "title": "High discordance of chest x-ray and CT for detection of pulmonary opacities in ED patients",
        "source": "Self et al.", "venue": "Am J Emerg Med 2013;31(2):401-405",
        "doi": "10.1016/j.ajem.2012.08.041", "pmid": "23083885",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC3556231",
        "links": [{"label": "PubMed record", "url": _pm("23083885")}, {"label": "DOI", "url": _doi("10.1016/j.ajem.2012.08.041")}],
        "summary": "In 3,423 emergency patients who had both a chest radiograph and a CT, the radiograph picked up under half "
                   "of the opacities that CT showed (sensitivity about 44%), although a clear film was reassuring more often "
                   "than not (specificity 93%). A clear radiograph therefore does not close the question when the history "
                   "is convincing.",
        "keywords": "normal radiograph clear film false negative early pneumonia sensitivity CT limitation clinical correlation",
    },
    # ---------------------------------------------------------------- covid-19
    {
        "id": "wong-2020", "kind": "primary",
        "tags": ["covid19", "pneumonia", "consolidation", "viral"],
        "title": "Frequency and distribution of chest radiographic findings in patients positive for COVID-19",
        "source": "Wong et al.", "venue": "Radiology 2020;296(2):E72-E78",
        "doi": "10.1148/radiol.2020201160", "pmid": "32101510",
        "url": _doi("10.1148/radiol.2020201160"),
        "links": [{"label": "PubMed record", "url": _pm("32101510")}],
        "summary": "In patients with proven COVID-19 the radiographic opacities were typically bilateral, peripheral and in "
                   "the lower zones, with the lower lobes (right more than left) affected most often. The first radiograph "
                   "was abnormal in roughly two thirds, so a clear film does not exclude infection.",
        "keywords": "covid-19 coronavirus chest radiograph bilateral peripheral lower zone ground-glass consolidation distribution sensitivity",
    },
    {
        "id": "covid-characteristic-pattern", "kind": "primary",
        "tags": ["covid19", "pneumonia", "viral"],
        "title": "A characteristic chest radiographic pattern in the setting of the COVID-19 pandemic",
        "source": "Radiology: Cardiothoracic Imaging", "venue": "Radiol Cardiothorac Imaging 2020;2(5)",
        "doi": "10.1148/ryct.2020200280", "pmid": "33778626",
        "url": _doi("10.1148/ryct.2020200280"),
        "links": [{"label": "PubMed record", "url": _pm("33778626")}],
        "summary": "A strictly defined pattern of bilateral, patchy or band-like ground-glass or consolidative opacity in a "
                   "peripheral, mid-to-lower distribution was highly specific for COVID-19 during the pandemic (about 97%) "
                   "but uncommon (sensitivity about 16%). Specificity and predictive value depend on how common the disease "
                   "is locally.",
        "keywords": "covid-19 characteristic pattern bilateral peripheral mid lower zone specificity predictive value ground-glass band-like",
    },
    {
        "id": "covid-serial-cxr-2020", "kind": "primary",
        "tags": ["covid19", "pneumonia", "viral"],
        "title": "Determinants of chest radiography sensitivity for COVID-19: a multi-institutional study in the United States",
        "source": "Radiology: Cardiothoracic Imaging", "venue": "Radiol Cardiothorac Imaging 2020;2(5):e200337",
        "doi": "10.1148/ryct.2020200337", "pmid": "33778628",
        "url": "https://pubs.rsna.org/doi/full/10.1148/ryct.2020200337",
        "links": [{"label": "PubMed record", "url": _pm("33778628")}],
        "summary": "Radiograph sensitivity for COVID-19 rose with time from symptom onset, from about 55% in the first two days "
                   "to about 79% after eleven days. An early normal film is common, and a repeat film can be more "
                   "informative than the first.",
        "keywords": "covid-19 radiograph sensitivity time since onset early normal repeat serial chest x-ray",
    },
    {
        "id": "jacobi-2020", "kind": "review",
        "tags": ["covid19", "pneumonia", "viral"],
        "title": "Portable chest X-ray in coronavirus disease-19 (COVID-19): a pictorial review",
        "source": "Jacobi et al.", "venue": "Clin Imaging 2020;64:35-42",
        "doi": "10.1016/j.clinimag.2020.04.001", "pmid": "32302927",
        "url": _pm("32302927"),
        "links": [{"label": "DOI", "url": _doi("10.1016/j.clinimag.2020.04.001")},
                  {"label": "Full text (PMC)", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7141645/"}],
        "summary": "Illustrates the usual portable-film appearances: hazy or patchy peripheral opacities, predominance in the "
                   "lower zones on both sides, and diffuse ground-glass and consolidative change in severe disease, "
                   "with serial films showing progression.",
        "keywords": "covid-19 portable chest x-ray patterns peripheral lower zones bilateral diffuse ground-glass progression",
    },
    {
        "id": "fleischner-covid-2020", "kind": "guideline",
        "tags": ["covid19", "pneumonia", "viral"],
        "title": "The role of chest imaging in patient management during the COVID-19 pandemic: Fleischner Society consensus",
        "source": "Fleischner Society, Rubin et al.", "venue": "Radiology 2020;296(1):172-180",
        "doi": "10.1148/radiol.2020201365",
        "url": _doi("10.1148/radiol.2020201365"),
        "summary": "Imaging is not routinely indicated for mild illness without risk factors for progression. It helps in "
                   "moderate to severe disease, when the patient is deteriorating, and when testing is slow or limited. "
                   "Imaging supports the clinical picture but does not replace a virological test.",
        "keywords": "covid-19 chest imaging indications mild moderate severe triage consensus statement RT-PCR",
    },
    {
        "id": "acr-covid-2020", "kind": "guideline",
        "tags": ["covid19", "viral", "pneumonia"],
        "title": "ACR recommendations for the use of chest radiography and CT for suspected COVID-19 infection",
        "source": "American College of Radiology", "venue": "ACR position statement, updated 22 March 2020",
        "url": "https://www.acr.org/Advocacy/Position-Statements/Recommendations-for-Chest-Radiography-and-CT-for-Suspected-COVID19-Infection",
        "summary": "Imaging findings in COVID-19 are not specific and overlap with influenza and other viral pneumonias, so "
                   "confirmation needs a viral test even when the film looks typical. CT should not be used to screen for "
                   "COVID-19 or as a first-line test.",
        "keywords": "covid-19 influenza viral pneumonia overlap nonspecific viral test confirmation CT not first line radiography",
    },
    {
        "id": "who-covid-clinical-2025", "kind": "guideline",
        "tags": ["covid19", "viral"],
        "title": "Clinical management of COVID-19: living guideline",
        "source": "World Health Organization", "venue": "June 2025 edition",
        "doi": "10.2471/B09467",
        "url": "https://www.who.int/publications/i/item/B09467",
        "summary": "Recommends collecting respiratory specimens for testing in every suspected case. For patients with "
                   "non-severe COVID-19 and a low suspicion of bacterial co-infection it recommends against empirical "
                   "antibiotics, and it suggests the same for severe disease.",
        "keywords": "covid-19 testing antigen NAAT clinical management antibiotics co-infection isolation severity",
    },
    # ---------------------------------------------------------------- effusion
    {
        "id": "pleural-bts-2010", "kind": "guideline",
        "tags": ["effusion"],
        "title": "Investigation of a unilateral pleural effusion in adults",
        "source": "BTS Pleural Disease Guideline, Hooper et al.", "venue": "Thorax 2010;65(Suppl 2):ii4-ii17",
        "doi": "10.1136/thx.2010.136978", "pmid": "20696693",
        "url": _doi("10.1136/thx.2010.136978"),
        "links": [{"label": "PubMed record", "url": _pm("20696693")}],
        "summary": "A unilateral effusion without an obvious cause needs diagnostic sampling. Bilateral effusions in a setting "
                   "that strongly suggests a transudate, particularly heart failure, can be treated for the cause first and "
                   "sampled only if features are atypical or there is no response to treatment.",
        "keywords": "pleural effusion unilateral bilateral thoracentesis transudate exudate heart failure sampling",
    },
    {
        "id": "pleural-procedures-2010", "kind": "guideline",
        "tags": ["effusion", "pneumothorax"],
        "title": "Pleural procedures and thoracic ultrasound",
        "source": "BTS Pleural Disease Guideline, Havelock et al.", "venue": "Thorax 2010;65(Suppl 2):ii61-ii76",
        "doi": "10.1136/thx.2010.137026", "pmid": "20696688",
        "url": _doi("10.1136/thx.2010.137026"),
        "links": [{"label": "PubMed record", "url": _pm("20696688")}],
        "summary": "Thoracic ultrasound should guide pleural aspiration and drain insertion, since it lowers complication "
                   "rates and confirms the size and position of a collection before any needle is placed.",
        "keywords": "ultrasound guidance aspiration drain pleural procedure complication",
    },
    {
        "id": "lights-1972", "kind": "primary",
        "tags": ["effusion"],
        "title": "Pleural effusions: the diagnostic separation of transudates and exudates",
        "source": "Light et al.", "venue": "Ann Intern Med 1972;77(4):507-513",
        "doi": "10.7326/0003-4819-77-4-507", "pmid": "4642731",
        "url": _pm("4642731"),
        "links": [{"label": "DOI", "url": _doi("10.7326/0003-4819-77-4-507")}],
        "summary": "Fluid is an exudate if the pleural-to-serum protein ratio exceeds 0.5, the pleural-to-serum LDH ratio "
                   "exceeds 0.6, or pleural LDH is above two thirds of the upper limit of normal for serum. Diuretics can "
                   "push a transudate into the exudate range.",
        "keywords": "light criteria exudate transudate protein LDH ratio pleural fluid analysis diuretics",
    },
    {
        "id": "effusion-volume", "kind": "review",
        "tags": ["effusion"],
        "title": "Pleural effusion (StatPearls): what the radiograph shows",
        "source": "StatPearls, NCBI Bookshelf", "venue": "NBK448189",
        "url": "https://www.ncbi.nlm.nih.gov/sites/books/NBK448189/",
        "links": [{"label": "Pleural effusion: diagnosis, treatment and management (PMC)", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC4753987/"}],
        "summary": "On an upright frontal film a meniscus and blunted costophrenic angle usually need more than about 200 mL of "
                   "fluid. A lateral decubitus view can show as little as 50 mL, and ultrasound is more sensitive still. "
                   "Supine films hide fluid because it layers behind the lung.",
        "keywords": "costophrenic blunting meniscus volume 200 mL supine layering decubitus ultrasound effusion sensitivity",
    },
    # ------------------------------------------------------------ heart / oedema
    {
        "id": "ctr-limits", "kind": "primary",
        "tags": ["cardiomegaly"],
        "title": "Limitations of cardiothoracic ratio derived from chest radiographs to predict real heart size (comparison with MRI)",
        "source": "Comparison of chest radiograph with cardiac MRI, via PubMed Central", "venue": "PMC8566609",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC8566609/",
        "links": [{"label": "Cardiomegaly (StatPearls)", "url": "https://www.ncbi.nlm.nih.gov/sites/books/NBK542296/"}],
        "summary": "A cardiothoracic ratio above 0.5 on an upright PA film is the usual cut-off for an enlarged heart, but it "
                   "correlates only weakly with true chamber size on MRI. Ratios between 45% and 55% are unreliable, and AP "
                   "or supine films overestimate heart size. Confirm suspected enlargement with echocardiography.",
        "keywords": "cardiothoracic ratio CTR cardiomegaly enlarged heart PA AP supine magnification echocardiography MRI",
    },
    {
        "id": "hf-esc-2021", "kind": "guideline",
        "tags": ["cardiomegaly", "edema", "effusion"],
        "title": "2021 ESC guidelines for the diagnosis and treatment of acute and chronic heart failure",
        "source": "European Society of Cardiology, McDonagh et al.", "venue": "Eur Heart J 2021;42(36):3599-3726",
        "doi": "10.1093/eurheartj/ehab368", "pmid": "34447992",
        "url": _doi("10.1093/eurheartj/ehab368"),
        "links": [{"label": "PubMed record", "url": _pm("34447992")}],
        "summary": "Natriuretic peptides help rule out heart failure when low (BNP under 35 or NT-proBNP under 125 pg/mL in "
                   "non-acute presentations; under 100 and 300 in acute ones). Echocardiography is recommended for every "
                   "patient with suspected heart failure, and the chest radiograph mainly looks for congestion and "
                   "alternative causes of breathlessness.",
        "keywords": "heart failure BNP NT-proBNP echocardiography congestion breathlessness orthopnoea oedema ankle swelling",
    },
    {
        "id": "edema-signs", "kind": "review",
        "tags": ["edema", "cardiomegaly", "effusion"],
        "title": "Cardiogenic pulmonary edema (StatPearls)",
        "source": "StatPearls, NCBI Bookshelf", "venue": "NBK544260",
        "url": "https://www.ncbi.nlm.nih.gov/sites/books/NBK544260/",
        "links": [{"label": "Pulmonary edema: pictorial review (PMC)", "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7607415/"}],
        "summary": "Radiographic signs build up with rising venous pressure: an enlarged vascular pedicle and upper-lobe blood "
                   "diversion, then Kerley B lines and peribronchial cuffing, and finally a perihilar 'bat-wing' haze with "
                   "pleural effusions. An enlarged heart usually accompanies cardiogenic oedema.",
        "keywords": "pulmonary oedema edema kerley B lines perihilar haze bat-wing cephalisation peribronchial cuffing bilateral effusion",
    },
    # ------------------------------------------------------------ nodule / cancer
    {
        "id": "fleischner-2017", "kind": "guideline",
        "tags": ["nodule", "mass"],
        "title": "Guidelines for management of incidental pulmonary nodules detected on CT images",
        "source": "Fleischner Society, MacMahon et al.", "venue": "Radiology 2017;284(1):228-243",
        "doi": "10.1148/radiol.2017161659", "pmid": "28240562",
        "url": _doi("10.1148/radiol.2017161659"),
        "links": [{"label": "PubMed record", "url": _pm("28240562")}],
        "summary": "Applies to adults aged 35 and over without known cancer or immunosuppression. For a single solid nodule, "
                   "under 6 mm needs no routine follow-up in low-risk patients, 6 to 8 mm needs CT at 6 to 12 months, and "
                   "over 8 mm calls for CT at three months, PET/CT or tissue sampling. Age, smoking, upper-lobe position, "
                   "spiculation and growth raise the risk.",
        "keywords": "pulmonary nodule solid size follow-up CT PET risk smoking spiculation upper lobe growth incidental",
    },
    {
        "id": "nodule-radiograph", "kind": "primary",
        "tags": ["nodule", "mass"],
        "title": "The solitary pulmonary nodule on chest radiography: can we really tell if the nodule is calcified?",
        "source": "Reader study of fourteen radiologists", "venue": "PubMed 11133566",
        "pmid": "11133566",
        "url": _pm("11133566"),
        "links": [{"label": "Solitary pulmonary nodule (StatPearls)", "url": "https://www.ncbi.nlm.nih.gov/sites/books/NBK556143/"}],
        "summary": "Radiologists detected calcium in a nodule on a plain film with only about 50% sensitivity, and some nodules "
                   "called 'definitely calcified' were not. Without proof of long-term stability, a low threshold for CT is "
                   "reasonable. Compare with any earlier films, and use CT to confirm the nodule and describe its size, "
                   "density and margin.",
        "keywords": "nodule radiograph confirm CT prior films comparison calcification stability low threshold",
    },
    {
        "id": "nice-ng12", "kind": "guideline",
        "tags": ["nodule", "mass"],
        "title": "Suspected cancer: recognition and referral, lung and pleural cancers (NG12, section 1.1)",
        "source": "NICE guideline NG12", "venue": "National Institute for Health and Care Excellence; check for the current version",
        "url": "https://www.nice.org.uk/guidance/ng12/chapter/recommendations-organised-by-site-of-cancer",
        "summary": "Chest X-ray findings that suggest lung cancer, or unexplained haemoptysis at age 40 or over, should go "
                   "through the suspected-cancer pathway. Offer an urgent chest X-ray at 40 and over with two or more "
                   "unexplained symptoms (cough, fatigue, breathlessness, chest pain, weight loss, appetite loss), or one "
                   "if they have ever smoked.",
        "keywords": "lung cancer haemoptysis weight loss persistent cough smoker referral urgent chest x-ray suspected cancer pathway",
    },
    {
        "id": "tb-who-2021", "kind": "guideline",
        "tags": ["consolidation", "nodule", "mass", "pneumonia"],
        "title": "WHO consolidated guidelines on tuberculosis, Module 2: screening, systematic screening for tuberculosis disease",
        "source": "World Health Organization", "venue": "Geneva, 2021",
        "url": "https://www.who.int/publications/i/item/9789240022676",
        "links": [{"label": "Full guideline (WHO IRIS)", "url": "https://iris.who.int/handle/10665/340255"}],
        "summary": "Chest radiography, with or without computer-aided detection, is a recommended screening and triage tool for "
                   "tuberculosis in people aged 15 and over. A radiograph is a screening test, not a diagnosis: a positive "
                   "screen is followed by a WHO-recommended rapid molecular test.",
        "keywords": "tuberculosis TB screening triage chest radiography computer-aided detection sputum Xpert weight loss night sweats cough",
    },
    # ------------------------------------------------------------ pneumothorax
    {
        "id": "ptx-bts-2010", "kind": "guideline",
        "tags": ["pneumothorax"],
        "title": "Management of spontaneous pneumothorax: BTS pleural disease guideline 2010",
        "source": "BTS Pleural Disease Guideline, MacDuff et al.", "venue": "Thorax 2010;65(Suppl 2):ii18-ii31",
        "doi": "10.1136/thx.2010.136986", "pmid": "20696690",
        "url": _doi("10.1136/thx.2010.136986"),
        "links": [{"label": "PubMed record", "url": _pm("20696690")}],
        "summary": "A rim of 2 cm or more at the level of the hilum counts as a large pneumothorax. Breathless patients need "
                   "intervention whatever the size. Small primary pneumothoraces without breathlessness can be observed, "
                   "while secondary pneumothorax in underlying lung disease calls for a more cautious, in-hospital approach.",
        "keywords": "pneumothorax spontaneous size rim 2 cm breathless observation aspiration drain secondary primary sudden chest pain",
    },
    # ---------------------------------------------------------- viral / bacterial
    {
        "id": "covid-viral-overlap", "kind": "guideline",
        "tags": ["viral"],
        "title": "Imaging overlap between COVID-19, influenza and other viral pneumonias (ACR statement)",
        "source": "American College of Radiology", "venue": "ACR position statement, updated 22 March 2020",
        "url": "https://www.acr.org/Advocacy/Position-Statements/Recommendations-for-Chest-Radiography-and-CT-for-Suspected-COVID19-Infection",
        "summary": "Viral pneumonias, including influenza, H1N1, SARS, MERS and COVID-19, share overlapping imaging features, "
                   "so the pattern alone cannot name the virus. Testing is what separates them.",
        "keywords": "viral pneumonia influenza H1N1 SARS MERS overlap perihilar interstitial nonspecific testing",
    },
]
