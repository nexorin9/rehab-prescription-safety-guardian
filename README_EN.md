# Rehabilitation Prescription Safety Guardian

Intercepts rehabilitation physiotherapy prescriptions from HIS, uses a "contraindication × physical factor" mutual exclusion knowledge graph and pure NLP semantic analysis to detect safety risks before prescription submission (e.g., prescribing high-frequency shockwave during acute fracture period), outputs CLI risk reports and HTML visualization reports, helping rehabilitation departments and clinical pharmacy avoid preventable safety events.

## Core Features

- **Mutual Exclusion Knowledge Graph**: YAML-based contraindication technique × contraindication type matrix
- **NLP Semantic Analysis**: Automatically extracts physiotherapy technique names, parameters, and treatment phases
- **Rules Engine**: Detects intra-prescription conflicts, cross-prescription conflicts, parameter out-of-bounds, and time window violations
- **Risk Scoring**: Multi-dimensional weighted risk scoring (low/medium/high/very high)
- **Multi-format Reports**: JSON/HTML/CSV output formats
- **Knowledge Base Management**: Supports hot-reload, validation, and viewing

## Technical Architecture

```
rehab-prescription-safety-guardian/
├── python/                  # Python core engine
│   ├── src/
│   │   ├── knowledge_base.py    # Knowledge graph loader
│   │   ├── knowledge_base_validator.py  # Schema validation
│   │   ├── nlp_extractor.py     # NLP extraction engine
│   │   ├── synonym_dictionary.py # Synonym dictionary
│   │   ├── rules_engine.py      # Mutual exclusion rule matching
│   │   ├── risk_scorer.py       # Risk scorer
│   │   ├── prescription.py      # Prescription data model
│   │   ├── prescription_checker.py  # Top-level checker
│   │   └── report_generator.py  # Report generator
│   └── tests/                 # Unit tests
├── cli/                     # TypeScript/Node.js CLI
│   ├── src/
│   │   ├── commands/         # CLI commands
│   │   └── utils/           # Utility functions
│   └── tests/               # CLI tests
├── templates/               # HTML templates
│   ├── report_template.html
│   └── viewer.html
├── data/                    # Data directory
│   ├── knowledge_base.yaml  # Contraindication knowledge graph
│   ├── synonym_dictionary.yaml  # Synonym dictionary
│   └── sample_prescriptions.json  # Sample prescriptions
└── docs/                   # Documentation
```

## Installation

### Environment Requirements

- Python 3.9+
- Node.js 18+

### Step 1: Install Python Engine

```bash
cd rehab-prescription-safety-guardian/python
pip install -r requirements.txt
pip install -e .  # Development mode installation
```

### Step 2: Install Node.js CLI

```bash
cd rehab-prescription-safety-guardian/cli
npm install
```

## Quick Start

### Python Engine

```bash
# Single prescription check (command line)
python main.py --text "Patient Zhang, 4 weeks post fracture surgery, given extracorporeal shockwave therapy"

# Specify output format (json/html/csv)
python main.py --text "Patient Zhang, 4 weeks post fracture surgery, given extracorporeal shockwave therapy" --format html --output result.html

# File batch check
python main.py --file data/sample_prescriptions.json --output results.json --format json

# Batch check entire directory
python main.py --batch-dir ./data --output ./results --format csv

# Knowledge base hot-reload (no restart needed after modifying knowledge_base.yaml)
python main.py --reload-kb
```

### Node.js CLI

```bash
# Single prescription check
npx ts-node src/index.ts check --text "Patient Zhang, 4 weeks post fracture surgery, given extracorporeal shockwave therapy"

# Specify output format
npx ts-node src/index.ts check --text "Patient Zhang, 4 weeks post fracture surgery, given extracorporeal shockwave therapy" --format html --output result.html

# Batch check directory
npx ts-node src/index.ts batch --dir ../data --output results/

# View all contraindication rules in knowledge base
npx ts-node src/index.ts kb --list

# Validate knowledge base
npx ts-node src/index.ts kb --validate

# Hot-reload knowledge base
npx ts-node src/index.ts kb --reload

# Generate summary report
npx ts-node src/index.ts report --input results/results.json --output report.csv --type summary
```

### Start Web API Service

```bash
# Start service (default port 3000)
npx ts-node src/index.ts serve --port 3000

# API Endpoints
# POST /check          - Single prescription check
# POST /check/batch    - Batch check
# GET  /knowledge-base - Get knowledge base status
```

### Sample Prescriptions

Sample prescription data is located in `data/sample_prescriptions.json`, including:

- **Normal prescriptions** (3): Compliant rehabilitation physiotherapy prescriptions
- **Low-risk prescriptions** (2): Minor parameter deviations
- **High-risk prescriptions** (2):
  - Prescribing shockwave during acute fracture period
  - Super SHORT wave + SHORT wave superposition and other prohibited combinations

## Knowledge Base Editing

The contraindication knowledge graph is defined in `data/knowledge_base.yaml`. You can directly edit the YAML file to modify contraindication rules.

### Knowledge Base Structure

```yaml
contraindications:
  - id: CONTRA_001
    name: Acute fracture period
    description: Within 4 weeks after fracture
    severity: high

forbidden_pairs:
  - technique: Extracorporeal shockwave
    contraindications: [CONTRA_001, CONTRA_002]
    reason: Shockwave may aggravate injury

parameter_bounds:
  - technique: Extracorporeal shockwave
    parameter: Intensity
    max_value: 4.0
    unit: bar

timing_windows:
  - technique: Extracorporeal shockwave
    contraindications: [CONTRA_001]
    window_days: 28
```

### Hot-Reload Knowledge Base

After modifying `knowledge_base.yaml`:

**Python Engine:**
```bash
python main.py --reload-kb
```

**Node.js CLI:**
```bash
npx ts-node src/index.ts kb --reload
```

## Output Formats

### JSON Format

Structured results, easy for program secondary processing:

```json
{
  "prescription_id": "RX001",
  "patient_id": "P001",
  "risk_level": "高",
  "risk_score": 78,
  "violations": [
    {
      "technique": "体外冲击波",
      "contraindication": "骨折急性期",
      "rule": "FORBIDDEN_PAIR",
      "severity": "high",
      "suggestion": "建议在骨折4周后进行冲击波治疗"
    }
  ]
}
```

### HTML Format

Visual report with risk color blocks and rectification checklist, can be opened directly in browser or printed.

### CSV Format

Table format, easy for IT department secondary analysis or Excel processing.

## HTML Visualization Tools

- **Report Viewer** `templates/viewer.html`: Upload JSON report files, display risk scores, violation lists, and rectification suggestions
- **Knowledge Base Manager** `templates/kb_manager.html`: View, edit, and validate knowledge base rules

Open these two HTML files directly in the browser to use, no backend required.

## Troubleshooting

### Python Engine Common Issues

**Q: pip install -e . fails**
```bash
# Ensure you are in python/ directory
cd rehab-prescription-safety-guardian/python
pip install -r requirements.txt
```

**Q: Module not found**
```bash
# Reinstall
pip uninstall rehab-prescription-safety-guardian
pip install -e .
```

### Node.js CLI Common Issues

**Q: ts-node command not found**
```bash
cd cli
npm install
npx ts-node src/index.ts check --help
```

**Q: serve command port occupied**
```bash
# Use another port
npx ts-node src/index.ts serve --port 8080
```

### Common Error Messages

| Error Message | Cause | Solution |
|---------------|-------|----------|
| `Knowledge base not found` | knowledge_base.yaml does not exist | Check data/ directory |
| `Invalid YAML format` | YAML format error | Use yaml validator to check |
| `Python engine not found` | Python not installed | pip install -e . |

## Dependencies

### Python Dependencies

```bash
pip install -r python/requirements.txt
```

### Node.js Dependencies

```bash
cd cli
npm install
```

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
