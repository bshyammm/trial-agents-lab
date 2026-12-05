import json, re, random

AREAS = ["obesity", "alzheimers", "nsclc"]
LOW_ACCRUAL = re.compile(
    r"accru|enrol|recruit|insufficient (participants|patients|subjects)", re.I
)
random.seed(0)

for area in AREAS:
    with open(f"data/raw/{area}.json") as f:
        studies = json.load(f)

    matched, missed, blank = [], [], 0
    for s in studies:
        p = s["protocolSection"]
        if p["statusModule"]["overallStatus"] != "TERMINATED":
            continue
        nct = p["identificationModule"]["nctId"]
        why = p["statusModule"].get("whyStopped", "").strip()
        if not why:
            blank += 1
        elif LOW_ACCRUAL.search(why):
            matched.append((nct, why))
        else:
            missed.append((nct, why))

    total = len(matched) + len(missed) + blank
    print(f"\n=== {area}: {total} terminated ===")
    print(f"  low accrual (keyword): {len(matched)}")
    print(f"  other reason: {len(missed)}")
    print(f"  no reason given: {blank}")

    print("  sample matches (check for false positives):")
    for nct, why in random.sample(matched, min(5, len(matched))):
        print(f"    {nct}: {why[:100]}")
    print("  sample misses (check for low accrual we missed):")
    for nct, why in random.sample(missed, min(10, len(missed))):
        print(f"    {nct}: {why[:100]}")