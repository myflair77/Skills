"""온나라 문서등록대장(구분=접수) CSV 분석 도구.

분석 항목:
- 전체 건수, 기간, 상태 분포(이송 분리)
- 접수자(보고자)별 총건수·비중·월별 추이
- 시계열 담당자 전환(업무 이관) 추이: 발신처(sender_transitions)·키워드(keyword_transitions)
- 동일 제목·발신처(부서)별 분기 패턴(same_title_sender_splits)
- 상태='이송' 전담 발신처 및 처리자
- 고순도 발신처(n>=10, purity>=65%) 매핑
- 접수자별 특화 키워드 및 대표 최근 문서 예시
"""
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

STOPWORDS = {
    "알림", "제출", "요청", "협조", "결과", "보고", "안내", "계획", "관련", "추진", "실적",
    "현황", "내역", "시행", "변경", "승인", "회신", "전달", "배포", "공고", "홍보",
    "경기도", "및", "대한", "통보", "실시", "사항", "개정", "여부", "대상", "조치",
    "확인", "선정", "참석", "개최", "운영", "관리", "지원", "사업", "조사", "점검",
    "발생", "검사", "평가", "자료", "하반기", "상반기", "분기", "관한", "따른", "의한",
}


def load_csv_text(path: Path):
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
        try:
            return raw.decode(enc), enc
        except Exception:
            continue
    return raw.decode("cp949", errors="replace"), "cp949-replace"


def find_col(header, candidates):
    for c in candidates:
        for i, h in enumerate(header):
            if c in h.replace(" ", ""):
                return i
    return None


def tokenize_ko(title):
    cleaned = re.sub(r"[^가-힣A-Za-z0-9\s]", " ", title)
    return [
        t for t in cleaned.split()
        if len(t) >= 2 and t not in STOPWORDS and not re.fullmatch(r"\d+(년|월|차|분기)?", t)
    ]


def detect_transitions(monthly_map, months, min_before=3, min_after=3, min_purity=0.60, max_results=60):
    """월별 접수자 분포에서 '과거 A -> YYYY-MM부터 B' 업무 이관/전환 패턴을 검출."""
    transitions = []
    if len(months) < 2:
        return transitions

    for key, ym_counter in monthly_map.items():
        total_all = sum(c for ym in months for c in ym_counter[ym].values())
        if total_all < min_before + min_after:
            continue

        best = None
        for idx in range(1, len(months)):
            before_ms = months[:idx]
            after_ms = months[idx:]
            bc = Counter()
            ac = Counter()
            for m in before_ms:
                bc.update(ym_counter[m])
            for m in after_ms:
                ac.update(ym_counter[m])
            btot = sum(bc.values())
            atot = sum(ac.values())
            if btot < min_before or atot < min_after:
                continue

            old_rep, old_cnt = bc.most_common(1)[0]
            new_rep, new_cnt = ac.most_common(1)[0]
            if old_rep == new_rep:
                continue

            old_pur = old_cnt / btot
            new_pur = new_cnt / atot
            # 전환 이전에도 old_rep가 주도했고, 전환 이후에는 new_rep가 뚜렷하게 주도
            if old_pur >= 0.50 and new_pur >= min_purity:
                score = (new_pur * old_pur) * min(btot, atot)
                if best is None or score > best["score"]:
                    monthly_top = {}
                    for m in months:
                        mc = ym_counter[m]
                        mt = sum(mc.values())
                        if mt:
                            top_r, top_n = mc.most_common(1)[0]
                            monthly_top[m] = f"{top_r}({top_n}/{mt})"
                    best = {
                        "key": key,
                        "transition_month": months[idx],
                        "old_rep": old_rep,
                        "old_share": round(old_pur * 100, 1),
                        "old_count": old_cnt,
                        "old_total": btot,
                        "new_rep": new_rep,
                        "new_share": round(new_pur * 100, 1),
                        "new_count": new_cnt,
                        "new_total": atot,
                        "total": total_all,
                        "monthly_top": monthly_top,
                        "summary": f"과거 {old_rep}({old_cnt}/{btot}, {old_pur*100:.0f}%) → {months[idx]}부터 {new_rep}({new_cnt}/{atot}, {new_pur*100:.0f}%)로 전환 (현재 {new_rep} 추천)",
                        "score": score,
                    }
        if best:
            best.pop("score", None)
            transitions.append(best)

    transitions.sort(key=lambda z: (-z["new_share"], -z["new_total"], z["transition_month"]))
    return transitions[:max_results]


def normalize_title_base(title):
    """동일 유형 공문 그룹핑을 위해 공백 및 말미 업체/회차/날짜 표기를 제거."""
    t = re.sub(r"\s+", " ", title).strip()
    t = re.sub(r"\s*[\(\[].*?[\)\]]\s*$", "", t).strip()
    t = re.sub(r"\s*_\S+$", "", t).strip()
    return t


def detect_title_sender_splits(records, min_total=4, max_results=40):
    """같은 제목이라도 발신처(부서)에 따라 접수대상자가 달라지는 사례 검출."""
    title_groups = defaultdict(list)
    for x in records:
        base = normalize_title_base(x["title"])
        if len(base) >= 6:
            title_groups[base].append(x)

    splits = []
    for base, items in title_groups.items():
        if len(items) < min_total:
            continue
        rep_c = Counter(x["rep"] for x in items)
        if len(rep_c) < 2:
            continue
        top_title_cnt = rep_c.most_common(1)[0][1]
        title_purity = top_title_cnt / len(items)

        by_sender = defaultdict(Counter)
        for x in items:
            by_sender[x["sender"]][x["rep"]] += 1
        if len(by_sender) < 2:
            continue

        # 발신처별 최빈 접수자가 2명 이상으로 갈리는지 확인
        sender_winners = {}
        weighted_hits = 0
        for s, sc in by_sender.items():
            w_rep, w_cnt = sc.most_common(1)[0]
            sender_winners[s] = (w_rep, w_cnt, sum(sc.values()))
            weighted_hits += w_cnt

        distinct_winners = {v[0] for v in sender_winners.values()}
        if len(distinct_winners) < 2:
            continue

        sender_purity = weighted_hits / len(items)
        # 발신처로 나눴을 때 순도가 유의미하게 올라가는 경우만 추출
        if sender_purity >= 0.78 and (sender_purity - title_purity >= 0.12 or title_purity <= 0.75):
            top_senders = sorted(
                [
                    {
                        "sender": s,
                        "top_rep": wr,
                        "count": wc,
                        "total": wt,
                        "purity": round(wc / wt * 100, 1),
                    }
                    for s, (wr, wc, wt) in sender_winners.items()
                ],
                key=lambda z: (-z["total"], z["sender"]),
            )
            splits.append({
                "title_base": base,
                "total": len(items),
                "title_only_purity": round(title_purity * 100, 1),
                "sender_split_purity": round(sender_purity * 100, 1),
                "distinct_winners": sorted(distinct_winners),
                "by_sender": top_senders[:10],
            })

    splits.sort(key=lambda z: (-z["total"], -(z["sender_split_purity"] - z["title_only_purity"])))
    return splits[:max_results]


def main():
    if len(sys.argv) < 3:
        print("Usage: python analyze_rules.py <input.csv> <output.json>")
        sys.exit(1)

    csv_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2])
    text, used_enc = load_csv_text(csv_path)
    reader = csv.reader(text.splitlines())
    header = next(reader)
    rows = list(reader)

    i_date = find_col(header, ["보고일자", "일자", "등록일자"])
    i_title = find_col(header, ["제목"])
    i_sender = find_col(header, ["수(발)신자", "발신자", "수신자"])
    i_rep = find_col(header, ["보고자", "접수자", "담당자"])
    i_status = find_col(header, ["상태"])
    i_type = find_col(header, ["종류"])

    records = []
    for r in rows:
        if len(r) <= max(i_date, i_title, i_sender, i_rep):
            continue
        date = r[i_date].strip()
        m = re.search(r"(\d{4})[.\-/](\d{2})[.\-/](\d{2})", date)
        ym = f"{m.group(1)}-{m.group(2)}" if m else "unknown"
        records.append({
            "date": date,
            "ym": ym,
            "title": r[i_title].strip(),
            "sender": re.sub(r"\s+", " ", r[i_sender]).strip(),
            "rep": r[i_rep].strip() or "(미지정)",
            "status": r[i_status].strip() if i_status is not None and i_status < len(r) else "",
            "type": r[i_type].strip() if i_type is not None and i_type < len(r) else "",
        })

    months = sorted({x["ym"] for x in records if x["ym"] != "unknown"})
    recent_months = months[-2:] if len(months) >= 2 else months
    dates_sorted = sorted(x["date"] for x in records if x["ym"] != "unknown")

    rep_counts = Counter(x["rep"] for x in records)
    rep_monthly = defaultdict(Counter)
    sender_rep = defaultdict(Counter)
    sender_status = defaultdict(Counter)
    rep_senders = defaultdict(Counter)
    global_tok = Counter()
    rep_tok = defaultdict(Counter)
    rep_examples = defaultdict(list)
    sender_ym_rep = defaultdict(lambda: defaultdict(Counter))
    kw_ym_rep = defaultdict(lambda: defaultdict(Counter))

    for x in records:
        rep = x["rep"]
        ym = x["ym"]
        rep_monthly[rep][ym] += 1
        sender_rep[x["sender"]][rep] += 1
        sender_status[x["sender"]][x["status"]] += 1
        rep_senders[rep][x["sender"]] += 1
        if ym != "unknown":
            sender_ym_rep[x["sender"]][ym][rep] += 1
        for t in set(tokenize_ko(x["title"])):
            global_tok[t] += 1
            rep_tok[rep][t] += 1
            if ym != "unknown":
                kw_ym_rep[t][ym][rep] += 1
        if len(rep_examples[rep]) < 6 and ym in recent_months:
            rep_examples[rep].append(f"[{x['date']}] {x['status']} | {x['title']} ({x['sender']})")

    # 시계열 담당자 전환(업무 이관) 추이 검출
    sender_transitions = detect_transitions(sender_ym_rep, months, min_before=3, min_after=3, min_purity=0.60, max_results=50)
    keyword_transitions = detect_transitions(kw_ym_rep, months, min_before=4, min_after=3, min_purity=0.65, max_results=60)

    # 동일 제목 · 발신처(부서)별 분기 패턴 검출
    same_title_sender_splits = detect_title_sender_splits(records, min_total=4, max_results=40)

    # 이송 패턴 분석
    transfers = [x for x in records if x["status"] == "이송"]
    transfer_senders = [
        {"sender": s, "transfer_count": sc["이송"], "total": sum(sc.values()),
         "transfer_pct": round(sc["이송"] / sum(sc.values()) * 100, 1)}
        for s, sc in sender_status.items()
        if sc["이송"] >= 2 and sc["이송"] / sum(sc.values()) >= 0.5
    ]
    transfer_senders.sort(key=lambda z: (-z["transfer_pct"], -z["transfer_count"]))

    # 고순도 발신처
    high_purity_senders = []
    for s, c in sender_rep.items():
        tot = sum(c.values())
        if tot >= 10:
            top_rep, top_cnt = c.most_common(1)[0]
            pur = round(top_cnt / tot * 100, 1)
            if pur >= 65:
                high_purity_senders.append({
                    "sender": s, "total": tot, "top_rep": top_rep, "top_count": top_cnt, "purity": pur
                })
    high_purity_senders.sort(key=lambda z: (-z["purity"], -z["total"]))

    reporters = {}
    for name, cnt in rep_counts.most_common():
        dist_kw = []
        for t, c in rep_tok[name].most_common(200):
            g = global_tok[t]
            if c >= 4 and c / g >= 0.45:
                dist_kw.append({"kw": t, "count": c, "global": g, "purity": round(c / g * 100, 1)})
        dist_kw.sort(key=lambda z: (-z["count"] * (z["purity"] / 100.0)))
        reporters[name] = {
            "total": cnt,
            "share_pct": round(cnt / max(1, len(records)) * 100, 2),
            "recent_2m": sum(rep_monthly[name][m] for m in recent_months),
            "monthly": {m: rep_monthly[name][m] for m in months},
            "top_senders": [
                {"sender": s, "count": c, "total": sum(sender_rep[s].values()),
                 "purity": round(c / sum(sender_rep[s].values()) * 100, 1)}
                for s, c in rep_senders[name].most_common(8)
            ],
            "distinctive_keywords": dist_kw[:15],
            "examples": rep_examples[name],
        }

    output = {
        "encoding": used_enc,
        "total_records": len(records),
        "date_range": [dates_sorted[0], dates_sorted[-1]] if dates_sorted else [],
        "months": months,
        "status_dist": Counter(x["status"] for x in records).most_common(),
        "type_dist": Counter(x["type"] for x in records).most_common(),
        "transfer_total": len(transfers),
        "transfer_by_reporter": Counter(x["rep"] for x in transfers).most_common(),
        "transfer_senders_ge50pct": transfer_senders,
        "sender_transitions": sender_transitions,
        "keyword_transitions": keyword_transitions,
        "same_title_sender_splits": same_title_sender_splits,
        "high_purity_senders": high_purity_senders[:100],
        "reporters": reporters,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK: analyzed {len(records)} rows ({output['date_range']}) -> {out_path}")


if __name__ == "__main__":
    main()
