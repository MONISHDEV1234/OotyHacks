# Existing tools, forest department technology and affected stakeholders

Dec 19, 2026 · @Poorna

## Existing repos and open-source projects

About 27 open-source projects cover parts of the brief, but every one is single-modality and none detects unknown species as a built-in output. Every GitHub link below was checked to exist on 19 Dec 2026. Star counts could not be read from this environment.

### Acoustic

| Project | Repo | What it covers | Covers which brief requirement |
| --- | --- | --- | --- |
| BirdNET Analyzer (Cornell, Chemnitz) | [birdnet-team/BirdNET-Analyzer](https://github.com/birdnet-team/BirdNET-Analyzer) | Bird ID for 11,000+ species, location and date filtering, GUI and CLI | B (known species, audio) |
| BirdNET-Go | [tphakala/birdnet-go](https://github.com/tphakala/birdnet-go) | Real-time BirdNET on small devices with a web dashboard | B, dashboard |
| BirdNET-Pi | [Nachtzuster/BirdNET-Pi](https://github.com/Nachtzuster/BirdNET-Pi) | Raspberry Pi 24/7 bird recorder | B, edge |
| Perch (Google DeepMind) | [google-research/perch](https://github.com/google-research/perch) | Perch 2.0 bioacoustic model (14,795 classes), embeddings | B, D |
| Perch Hoplite | [google-research/perch-hoplite](https://github.com/google-research/perch-hoplite) | Embedding database, vector search, agile classifiers in under an hour | D, few-shot |
| OpenSoundscape (Kitzes Lab) | [kitzeslab/opensoundscape](https://github.com/kitzeslab/opensoundscape) | Python toolkit to train audio CNNs, localisation | B |
| Bioacoustics Model Zoo | [kitzeslab/bioacoustics-model-zoo](https://github.com/kitzeslab/bioacoustics-model-zoo) | One-line access to Perch, BirdNET and others | B |
| NatureLM-audio (Earth Species Project) | [earthspecies/NatureLM-audio](https://github.com/earthspecies/NatureLM-audio) | Audio-language model, zero-shot on unseen species; non-commercial licence | B, E |
| BioLingual | [david-rx/biolingual](https://github.com/david-rx/biolingual) | Audio-text model, zero-shot audio classification; Apache-2.0 | E |
| AnimalCLAP | [dahlian00/AnimalCLAP](https://github.com/dahlian00/AnimalCLAP) | Taxonomy-aware audio-text model, traits; 21 to 28% top-1 on 300 unseen species | E, F |
| BatDetect2 | [macaodha/batdetect2](https://github.com/macaodha/batdetect2) | Bat call detection and classification | B (bats) |
| Sound separation (MixIT) | [google-research/sound-separation](https://github.com/google-research/sound-separation) | Unsupervised separation of overlapping birdsong | B (overlap, noise) |
| noisereduce | [timsainb/noisereduce](https://github.com/timsainb/noisereduce) | Spectral-gating noise reduction | B (noise) |
| BirdSet | [DBD-research-group/BirdSet](https://github.com/DBD-research-group/BirdSet) | Benchmark and dataset for bird audio | Evaluation |
| Darksound | [ear-team/darksound](https://github.com/ear-team/darksound) | Meta-Embedded Clustering of unlabelled bird sounds; aims to surface clusters of possibly unknown species (85% clustering gain reported). The closest existing work to our unknown-cluster idea | D (clustering) |

### Camera traps and images

| Project | Repo | What it covers | Covers which brief requirement |
| --- | --- | --- | --- |
| MegaDetector | [agentmorris/MegaDetector](https://github.com/agentmorris/MegaDetector) | Animal, person, vehicle detector, species-agnostic | B (detection) |
| Pytorch-Wildlife / CameraTraps (Microsoft) | [microsoft/Pytorch-Wildlife](https://github.com/microsoft/Pytorch-Wildlife), [microsoft/CameraTraps](https://github.com/microsoft/CameraTraps) | MegaDetector v6 plus regional classifiers and a bioacoustics model | B |
| SpeciesNet (Google) | [google/cameratrapai](https://github.com/google/cameratrapai) | 2,000+ labels, country geofencing, taxonomic rollup; Apache-2.0 | B, partly F |
| BioCLIP 2 (Imageomics) | [Imageomics/bioclip-2](https://github.com/Imageomics/bioclip-2), [Imageomics/pybioclip](https://github.com/Imageomics/pybioclip) | Tree-of-life image model, 952k taxa, zero-shot | B, D, E |
| AddaxAI | [PetervanLunteren/AddaxAI](https://github.com/PetervanLunteren/AddaxAI) | Desktop camera-trap app: detection, species ID, verification, exports; MIT | B, dashboard |
| Zamba (DrivenData) | [drivendataorg/zamba](https://github.com/drivendataorg/zamba) | Species classification in camera-trap videos | B (video) |
| Wildbook (Wild Me) | [WildMeOrg/Wildbook](https://github.com/WildMeOrg/Wildbook) | Individual animal re-identification platform | Individual ID |

### Open-set, ecology and data standards

| Project | Repo | What it covers | Covers which brief requirement |
| --- | --- | --- | --- |
| Open-Insect benchmark | [RolnickLab/Open-Insect](https://github.com/RolnickLab/Open-Insect) | Benchmark of 36+ open-set methods on novel insect species | E |
| SINR | [elijahcole/sinr](https://github.com/elijahcole/sinr) | Species range maps learned from iNaturalist | F (ecological plausibility) |
| Camtrap DP | [tdwg/camtrap-dp](https://github.com/tdwg/camtrap-dp) | Standard format for sharing camera-trap data with GBIF | Data integration |

### Hosted platforms (not open source)

- [Wildlife Insights](https://wildlifeinsights.org/about): upload, AI ID and reports for camera traps; about 200M verified images.
- [Arbimon](https://rfcx.org/ecoacoustics) (Rainforest Connection): acoustic pattern matching, species models and soundscapes.
- [Limelight Rainforest](https://news.mongabay.com/2024/11/five-year-rainforest-tech-competition-culminates-with-four-winners/): XPRIZE-winning multimodal field system with custom drones and hardware, not released as software.

### What this shows

- No project fuses audio, images and ecological metadata in one pipeline.
- None outputs “unknown species” as a first-class result. The closest are SpeciesNet’s rollup to a higher taxon and the zero-shot audio-text models.
- Clustering of unknowns (Darksound, Perch Hoplite) and open-set benchmarks (Open-Insect) exist as separate research code, not in end-user tools.

## Technology officially used by Indian forest departments

Indian forest departments use technology mainly for tigers, patrolling and human-elephant conflict. Camera traps and AI are widespread, but they target a few large mammals. None of the official systems found here monitors biodiversity broadly, uses acoustics, or flags unknown species.

### National systems (NTCA and WII)

| System | Owner | What it does | Gap relative to the brief |
| --- | --- | --- | --- |
| [M-STrIPES](https://en.wikipedia.org/wiki/M-STrIPES) (Monitoring System for Tigers: Intensive Protection and Ecological Status) | NTCA with WII, since 2010 | Android app on forest guards’ phones with GPS: patrol routes, tiger sightings and deaths, wildlife crime, ecological observations. A [dashboard](https://wii.gov.in/m-stripes-1) shows patrol effort and encounter rates by country, state and division | Manual records by guards; no audio or automatic species detection |
| [CaTRAT](https://ntca.gov.in/a/monitoring-tigers/) (Camera Trap data Repository and Analysis Tool) | WII for NTCA | Sorts camera-trap photos into species automatically with neural-network models during the All India Tiger Estimation | Closed-set species list; camera traps only |
| [ExtractCompare](https://ntca.gov.in/a/monitoring-tigers/) | Used by WII | Identifies individual tigers over 1 year old from stripe patterns | Tigers only |
| All India Tiger Estimation 2022 | NTCA, WII, state departments | 32,588 camera-trap locations, about 47 million photos, 97,399 tiger photos, 3,080 tigers identified ([Deccan Herald](https://www.deccanherald.com/india/tiger-census-2022-worlds-most-extensive-wildlife-survey-1208246.html)) | Non-tiger photos are a largely untapped biodiversity record |

### Tamil Nadu and the Nilgiris

| System | Where | What it does | Source |
| --- | --- | --- | --- |
| AI-based elephant early warning on railway tracks | Madukkarai range, Coimbatore Forest Division (Bolampatti Block-I, Solakarai beat) | 12 towers with thermal and normal cameras every 500 m, each covering 150 m either side. Alerts station masters and loco pilots | [IndiaAI](https://indiaai.gov.in/article/tamil-nadu-officially-launches-ai-to-prevent-elephant-death-on-railway-tracks) |
| Elephant monitoring command network | Seven forest ranges of Coimbatore district | Thermal and rotating cameras, sensors and wireless intranet; command centres tell lone elephants from herds | [TANII](https://tanii.tn.gov.in/?p=225679) |
| Gudalur AI command centre for human-wildlife conflict | Gudalur Forest Division, Nilgiris (launched Dec 2025) | 46 conflict hotspots: 34 AI cameras, 12 AI systems with 360-degree detection, 2 thermal drones, 24/7 hub, toll-free helpline. Cost Rs 6 crore | [DT Next](https://www.dtnext.in/news/tamilnadu/ai-in-the-jungle-tns-command-centre-in-gudalur-to-manage-human-wildlife-conflict) |
| Synchronised Nilgiri tahr survey (2024) | 140 blocks across 13 forest divisions in Tamil Nadu and Kerala | Bounded count and double-observer methods by field teams; about 1,031 tahrs in Tamil Nadu, 1,858 across the TN–Kerala region | [DT Next](https://www.dtnext.in/amp/story/news/tamilnadu/synchronised-survey-in-tn-kerala-around-2900-nilgiri-tahrs-in-western-ghats-815835) |
| Tamil Nadu Synchronised Bird Estimate 2025 | 1,093 spots in all 38 districts | Transect and point counts by staff and volunteers, entered in online forms and a Google spreadsheet; 401 species recorded | [TN Forest Department report](https://www.forests.tn.gov.in/frontend/gos/TAMIL_NADU_SYNCHRONISED_BIRD_ESTIMATE_2025_-_TERRESTRIAL_BIRDS0.pdf) |

### Neighbouring states and other deployments

| System | Where | What it does | Source |
| --- | --- | --- | --- |
| AI wildlife surveillance cameras | Mankulam division, Kerala | Jetson Nano edge device identifies elephants, gaur, tigers, leopards, wild boar; Telegram alert in 30 to 60 s; unit cost under Rs 5,000 | [Indian Masterminds](https://indianmasterminds.com/features/beyond-headlines/how-ai-is-saving-lives-conserving-biodiversity-in-mankulam-forest-kerala) |
| Command and control centres with AI cameras and thermal drones | Nagarahole, MM Hills, Kali, Madikeri; more planned incl. Bandipur and BRT, Karnataka (Dec 2025) | Human-wildlife conflict monitoring | [South First](https://thesouthfirst.com/karnataka/karnataka-turns-to-ai-cameras-and-thermal-drones-to-curb-rising-human-wildlife-conflicts) |
| TrailGuard AI (Nightjar Technologies) | Kanha–Pench corridor, Dudhwa, Similipal; 14 locations in 5 states | On-camera AI classifies animal, human, vehicle; alerts in about 30 to 42 s; caught armed poachers in Kishanpur. About Rs 50,000 per unit | [BioScience study](https://academic.oup.com/bioscience/article/73/10/748/7261057), [Insights](https://www.insightsonindia.com/2025/02/19/trailguard-ai/) |

### What this shows

- **Focus is protection and conflict, not discovery.** Official AI targets tigers, elephants and poachers. Birds, amphibians, insects and unknown species get no automated tools.
- **Acoustics is absent.** No official system found uses sound, even though the Tamil Nadu bird estimate still relies on manual counts entered in spreadsheets.
- **Closed-set everywhere.** CaTRAT, TrailGuard and the conflict cameras classify into fixed lists; anything new is missed or mislabelled.
- **Infrastructure already exists.** Camera networks, command centres and the M-STrIPES dashboard are in place, so a new tool could plug into data the departments already collect.

## Stakeholders affected by a new solution

At least 16 groups would feel the effects of a platform that detects known and unknown species from sound and camera traps. Most of them gain time or new data. Communities and rare species also carry real risks, mainly around location data and surveillance.

### Government and regulators

| Stakeholder | How they are affected | Risks or burdens for them |
| --- | --- | --- |
| Tamil Nadu Forest Department, Nilgiris and Gudalur divisions, Mudumalai Tiger Reserve | Their existing camera networks and command centres would also produce species inventories and “unusual observation” alerts, not just elephant or tiger alerts | Staff time to review flagged unknowns; training; integration with current systems |
| Frontline staff (forest guards, watchers) | Fewer hours sorting photos and doing manual counts like the 2025 bird estimate | Fear of being replaced; low connectivity in the field; another app next to M-STrIPES |
| NTCA and WII | Non-tiger images from the tiger estimation (about 47M photos in 2022) become usable biodiversity data | Need to validate a new tool before it enters official methods |
| National Biodiversity Authority, Tamil Nadu Biodiversity Board, Biodiversity Management Committees | Species records could feed People’s Biodiversity Registers. India has 277,000+ BMCs and 273,000+ registers, and the e-PBR digitisation pilot is running in Tamil Nadu ([GIZ fact sheet](https://www.giz.de/sites/default/files/media/pkb-document/2025-12/giz2025-en-development-national-framework-electronic-peoples-biodiversity-registers-india-fact-sheet.pdf)) | Questions of data ownership and benefit sharing under the Biological Diversity Act |
| MoEFCC and national reporting | Better species-occurrence data for India’s targets under the Kunming-Montreal Global Biodiversity Framework | Data quality and standardisation requirements |
| Indian Railways (Southern Railway) | Extra species and activity data along tracks already monitored for elephants at Madukkarai | Minimal; possible demand for new alert types |

### Science and conservation

| Stakeholder | How they are affected | Risks or burdens for them |
| --- | --- | --- |
| Taxonomists (ZSI, BSI, universities) | A ranked queue of possible new species with sound, photos, place and time, instead of searching raw files. India recorded 483 animal species new to science in 2025 | False alarms cost expert time; a flagged cluster is not a described species until specimens are studied |
| Ecologists and acoustic researchers (WII, NCF, IISER Tirupati, IISc) | Faster analysis of long recordings and camera-trap sets; comparable data across sites | Must trust and audit the model; licence and data-sharing terms |
| Conservation NGOs (WWF-India, WCS-India, Nature Conservation Foundation) | Cheaper monitoring of restoration sites and corridors | Funding to deploy recorders |
| Global data networks (GBIF, eBird and Bird Count India, iNaturalist, India Biodiversity Portal) | New occurrence records from the Western Ghats, an under-represented region | Need for standard formats and verified records |
| Tool builders (BirdNET, Perch, MegaDetector, Wildlife Insights teams) | Feedback on where their models fail on Indian species; unknown clusters as future training data | None significant |
| Students and future hackathon or research teams | Open dataset of unknown clusters and a reusable pipeline to build on | Depends on how openly results are released |

### Communities and the public

| Stakeholder | How they are affected | Risks or burdens for them |
| --- | --- | --- |
| Indigenous communities of the Nilgiris, including Tamil Nadu’s six particularly vulnerable tribal groups (Toda, Kota, Kurumbas, Irular, Paniyan, Kattunayakan; [TN Tribal Welfare](https://tntribalwelfare.tn.gov.in/pvtg.php)) | Their traditional knowledge of local species could be documented and credited; possible paid roles as parabiologists | Microphones and cameras near villages raise privacy and surveillance concerns; knowledge used without consent or benefit sharing |
| Farmers, tea and coffee estate workers, villages in conflict zones | Broader wildlife activity data could improve existing early-warning systems such as the Gudalur centre | Recordings of human voices; mistrust if data is used for enforcement |
| Eco-tourism operators and visitors | Species-rich trails and soundscapes as attractions | Pressure on sensitive sites if locations are publicised |
| Citizen scientists and birders | “Unusual observation” flags route their recordings to experts | Over-reliance on automated IDs |

### The species themselves

- **Benefit:** rare, cryptic and undescribed species get detected earlier, which can lead to protection. About 86% of species on Earth are still undescribed.
- **Risk:** precise locations of rare species can help poachers and collectors. iNaturalist hides sensitive species inside a 0.2° × 0.2° area, about 500 km² ([iNaturalist help](https://help.inaturalist.org/en/support/solutions/articles/151000233080-how-does-inaturalist-protect-the-locations-of-sensitive-species-)), and a study asked whether poachers can find animals from public camera-trap images ([arXiv 2106.11236](https://arxiv.org/pdf/2106.11236)).

## Sources

- [M-STrIPES (Wikipedia)](https://en.wikipedia.org/wiki/M-STrIPES), [NTCA M-STrIPES page](https://ntca.gov.in/a/m-stripes/), [WII M-STrIPES](https://wii.gov.in/m-stripes-1)
- [NTCA: Monitoring tigers](https://ntca.gov.in/a/monitoring-tigers/) (CaTRAT, ExtractCompare)
- [Tiger census 2022](https://www.deccanherald.com/india/tiger-census-2022-worlds-most-extensive-wildlife-survey-1208246.html) (Deccan Herald)
- [Tamil Nadu AI elephant early warning](https://indiaai.gov.in/article/tamil-nadu-officially-launches-ai-to-prevent-elephant-death-on-railway-tracks) (IndiaAI)
- [Coimbatore elephant monitoring](https://tanii.tn.gov.in/?p=225679) (TANII)
- [Gudalur AI command centre](https://www.dtnext.in/news/tamilnadu/ai-in-the-jungle-tns-command-centre-in-gudalur-to-manage-human-wildlife-conflict) (DT Next)
- [Nilgiri tahr synchronised survey 2024](https://www.dtnext.in/amp/story/news/tamilnadu/synchronised-survey-in-tn-kerala-around-2900-nilgiri-tahrs-in-western-ghats-815835) (DT Next)
- [Tamil Nadu Synchronised Bird Estimate 2025](https://www.forests.tn.gov.in/frontend/gos/TAMIL_NADU_SYNCHRONISED_BIRD_ESTIMATE_2025_-_TERRESTRIAL_BIRDS0.pdf) (TN Forest Department)
- [Mankulam AI cameras, Kerala](https://indianmasterminds.com/features/beyond-headlines/how-ai-is-saving-lives-conserving-biodiversity-in-mankulam-forest-kerala)
- [Karnataka AI cameras and drones](https://thesouthfirst.com/karnataka/karnataka-turns-to-ai-cameras-and-thermal-drones-to-curb-rising-human-wildlife-conflicts) (South First)
- [TrailGuard AI study](https://academic.oup.com/bioscience/article/73/10/748/7261057) (BioScience) and [TrailGuard AI overview](https://www.insightsonindia.com/2025/02/19/trailguard-ai/)
- [e-PBR fact sheet](https://www.giz.de/sites/default/files/media/pkb-document/2025-12/giz2025-en-development-national-framework-electronic-peoples-biodiversity-registers-india-fact-sheet.pdf) (GIZ)
- [Tamil Nadu PVTGs](https://tntribalwelfare.tn.gov.in/pvtg.php)
- [iNaturalist sensitive species](https://help.inaturalist.org/en/support/solutions/articles/151000233080-how-does-inaturalist-protect-the-locations-of-sensitive-species-) and [Can poachers find animals from public camera trap images?](https://arxiv.org/pdf/2106.11236)
- [India adds 709 animal species in 2025](https://www.downtoearth.org.in/wildlife-biodiversity/india-adds-record-709-animal-species-in-2025-with-kerala-and-west-bengal-leading-discoveries) (Down To Earth)
- Repository links were checked to exist on GitHub on 19 Dec 2026; descriptions come from each project’s paper, docs or README, as cited in the earlier research doc.
