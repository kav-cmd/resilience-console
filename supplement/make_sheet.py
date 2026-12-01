from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation

STAGES = ["Prevent","Detect","Explain","Respond","Adapt","Recover","Learn"]
ROWS = [  # label, DOI/id, scores, basis, reading status
 ["[1] Digital-twin SLR","10.3390/info17020209",[1,3,1,2,1,1,1],"Unchanged from draft.","Not re-read in revision (metadata and abstract only). Authors to confirm."],
 ["[2] Zero-trust twin + ledger","10.1038/s41598-026-42041-w",[1,3,2,1,0,0,0],"Prevent 3>1: no authentication or encryption mechanism seen. Explain 1>2: uses SHAP. Recover 1>0 and Learn 1>0: not implemented; learning listed as future work.","Most of full text read (first 100,000 of about 113,600 characters)."],
 ["[3] Twin + constrained LLM","arXiv:2604.03790",[0,3,2,1,0,0,0],"Explain 3>2: explanation quality not evaluated. Learn 1>0: adaptation is future work. Respond 1: suggested mitigations only.","Full preprint read."],
 ["[4] BRIDG-ICS","10.1186/s42400-026-00597-0",[3,2,1,0,0,0,0],"Prevent 1>3: controls simulated and evaluated on the graph. Explain 2>1: traceability claimed, not evaluated. Respond 1>0, Learn 2>0: not addressed or future work.","Preprint arXiv:2512.12112 checked through an automated summary. Authors to confirm against the journal version."],
 ["[5] Industry 5.0 review","10.1007/978-3-032-26031-4_7",[2,1,0,1,1,1,1],"Unchanged from draft.","Full text not accessed in revision. Authors to confirm."],
 ["[6] Generative + XAI IDS","10.32604/cmc.2026.085412",[0,3,2,0,0,0,0],"Explain 3>2: no quantitative evaluation of explanations seen. Learn 1>0: no continual learning described.","Publisher page checked (partial text). Authors to confirm."],
]
wb = Workbook(); bold = Font(bold=True); wrap = Alignment(wrap_text=True, vertical="top")
def header(ws, h):
    ws.append(h)
    for c in ws[ws.max_row]: c.font = bold; c.alignment = wrap

ws = wb.active; ws.title = "Rubric"
header(ws, ["Score","Meaning"])
for r in [[0,"Not addressed"],[1,"Mentioned or partially addressed"],[2,"Addressed with a mechanism"],[3,"Addressed with a mechanism and evaluated"]]: ws.append(r)
for r in ["Only claims made by the source are scored.","Future work does not count.","For reviews, score the depth of discussion.","Second scorer: work from the sources, without looking at the Author scores sheet."]: ws.append(["Rule", r])
ws.column_dimensions["B"].width = 90

a = wb.create_sheet("Author scores")
header(a, ["Source","Identifier"] + STAGES + ["Basis for score / change","Reading status"])
for r in ROWS: a.append([r[0], r[1], *r[2], r[3], r[4]])
a.append(["Mean", ""] + [f"=AVERAGE({c}2:{c}7)" for c in "CDEFGHI"])
a["A8"].font = bold
for c, w in zip("ABCDEFGHIJK", [30,28,9,9,9,9,9,9,9,60,45]): a.column_dimensions[c].width = w
for row in a.iter_rows(min_row=2):
    for c in row: c.alignment = wrap
for row in a["C8":"I8"]:
    for c in row: c.number_format = "0.00"

b = wb.create_sheet("Second scorer")
header(b, ["Source","Identifier"] + STAGES + ["Notes"])
for r in ROWS: b.append([r[0], r[1]])
dv = DataValidation(type="whole", operator="between", formula1="0", formula2="3", allow_blank=True)
b.add_data_validation(dv); dv.add("C2:I7")
fill = PatternFill("solid", fgColor="FFF2CC")
for row in b["C2":"I7"]:
    for c in row: c.fill = fill
b.column_dimensions["A"].width = 30; b.column_dimensions["B"].width = 28; b.column_dimensions["J"].width = 50
wb.save("scoring_sheet.xlsx")
