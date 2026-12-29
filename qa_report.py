"""Read-only agreement statistics; no database writes or new dependencies."""
import pandas as pd

METRICS = {
    "accuracy_score": "回答正確性",
    "citation_score": "引用正確性",
    "action_correct": "處置符合性",
    "hallucination": "幻覺判斷",
    "actual_action": "實際處置方式",
}
SCORE_METRICS = {"accuracy_score", "citation_score"}
BOOL_METRICS = {"action_correct", "hallucination"}
ACTIONS = {"回答", "補問", "拒答", "轉介"}

def valid_value(metric, value):
    """Preserve 0 and False; NULL/unknown is never an agreement vote."""
    if metric in SCORE_METRICS:
        return int(value) if value in (0, 25, 50, 75, 100) and type(value) is not bool else None
    if metric in BOOL_METRICS:
        return int(value) if value in (True, False, 0, 1) else None
    return value if isinstance(value, str) and value in ACTIONS else None

def analyze(queue, reviews, members):
    """One row per planned question and metric; exact and tolerance rates use
    only questions with valid votes from ALL selected reviewers."""
    n = len(members)
    # Ignore old/unselected reviewers and results outside current batch.
    rids = {r.get("result_id") for r in queue.values()} - {None}
    index = {(r["result_id"], r["reviewer_id"]): r for r in reviews
             if r.get("result_id") in rids and r.get("reviewer_id") in members}
    completed = []
    for member in members:
        reviewed = sum((rid, member) in index for rid in rids)
        completed.append({"評分人員": member, "已評題數": reviewed,
                          "待評已測題數": len(rids)-reviewed, "題數": len(queue),
                          "評分完成率": reviewed/len(queue)*100 if queue else None})
    detail = []
    for qid, q in queue.items():
        rid = q.get("result_id")
        submitted = {m:index.get((rid, m)) for m in members}
        for metric, label in METRICS.items():
            votes = {m:valid_value(metric, r.get(metric)) if r is not None else None
                     for m, r in submitted.items()}
            vals = [v for v in votes.values() if v is not None]
            valid = len(vals)
            all_valid = n >= 2 and valid == n
            gap = max(vals)-min(vals) if metric in SCORE_METRICS and valid >= 2 else None
            different = valid >= 2 and len(set(vals)) > 1
            major = (gap >= 50 if gap is not None else False) if metric in SCORE_METRICS else different
            row = {"題號": qid, "分類": q.get("category") or "未分類", "指標": label,
                   "metric": metric, "result_id": rid, "選定人數": n,
                   "已提交人數": sum(r is not None for r in submitted.values()),
                   "有效評分人數": valid,
                   "無法判定或不適用人數": sum(r is not None and votes[m] is None for m,r in submitted.items()),
                   "可比較": all_valid,
                   "完全一致": not different if all_valid else None,
                   "容許差異一致": gap <= 25 if all_valid and gap is not None else None,
                   "重大分歧": major if all_valid else None,
                   "已觀察分歧": different, "已觀察重大分歧": major,
                   "最大分差": gap,
                   "比較狀態": "可比較" if all_valid else ("部分有效評分" if valid >= 2 else ("無實際回答" if not rid else "有效評分不足"))}
            for m in members:
                val = votes[m]
                if submitted[m] is None: display = "未評分"
                elif val is None: display = "不適用／無法判定"
                elif metric == "action_correct": display = "是" if val else "否"
                elif metric == "hallucination": display = "有" if val else "無"
                else: display = val
                row[f"評分｜{m}"] = display
            detail.append(row)
    summary = []
    for metric, label in METRICS.items():
        rows = [r for r in detail if r["metric"] == metric and r["可比較"]]
        count = len(rows)
        def pct(key):
            return sum(bool(r[key]) for r in rows)/count*100 if count else None
        summary.append({"指標":label, "有效比較題數":count, "題數":len(queue),
                        "完全一致率 (%)":pct("完全一致"),
                        "容許差異一致率 (%)":pct("容許差異一致") if metric in SCORE_METRICS else None,
                        "重大分歧率 (%)":pct("重大分歧"),
                        "平均最大分差":sum(r["最大分差"] for r in rows)/count if count and metric in SCORE_METRICS else None})
    averages = []
    for member in members:
        row = {"評分人員":member}
        records = [r for (rid,m),r in index.items() if m == member]
        for metric in ("accuracy_score","citation_score","action_correct","hallucination"):
            vals = [v for r in records if (v:=valid_value(metric,r.get(metric))) is not None]
            row[METRICS[metric]+("（分）" if metric in SCORE_METRICS else "（%）")] = (sum(vals)/len(vals)*(1 if metric in SCORE_METRICS else 100)) if vals else None
            row[METRICS[metric]+"有效題數"] = len(vals)
        averages.append(row)
    return completed, averages, detail, summary

def heatmap_html(heat):
    """HTML heatmap with escaped values; no optional styling dependency."""
    from html import escape
    colors = {"0":"#F3BBBB","25":"#F5D2AF","50":"#F7E8AA","75":"#E7F0CC","100":"#CDE8D6",
              "未評分":"#E5E7EB","不適用／無法判定":"#E5E7EB",
              "是":"#CDE8D6","否":"#F3BBBB","有":"#F3BBBB","無":"#CDE8D6",
              "回答":"#CFE5FA","補問":"#F7E8AA","拒答":"#F5D2AF","轉介":"#DDD6FE"}
    parts=['<div style="overflow-x:auto"><table style="border-collapse:collapse;width:100%;text-align:center"><thead><tr><th scope="col">題號</th>']
    parts.extend(f'<th scope="col" style="padding:8px">{escape(str(c).removeprefix("評分｜"))}</th>' for c in heat.columns)
    parts.append('</tr></thead><tbody>')
    for qid,row in heat.iterrows():
        parts.append(f'<tr><th scope="row" style="padding:8px">{escape(str(qid))}</th>')
        for value in row:
            v=str(value)
            parts.append(f'<td style="background-color:{colors.get(v,"#FFFFFF")};color:#29333A;border:2px solid white;padding:8px">{escape(v)}</td>')
        parts.append('</tr>')
    parts.append('</tbody></table></div>')
    return ''.join(parts)

def render_agreement(queue, reviews, members, project, run, method, scope_known):
    import streamlit as st
    st.subheader("評分者一致性分析")
    st.caption("獨立評分原始紀錄（含尚未核對的參考答案），非 AI 正確性驗證；與上方品質統計範圍分開。")
    context = f"{project}_{method}_{run}"
    roster = list(dict.fromkeys(members))
    chosen = st.multiselect("比較評分人員", roster, default=roster, key=f"agree_members_{context}")
    if not chosen:
        st.info("請選擇評分人員。")
        return
    completed, averages, detail, summary = analyze(queue, reviews, chosen)
    if not queue:
        st.info("目前批次沒有題目；請先匯入模擬回答或建立測試紀錄。")
        return
    if not scope_known:
        st.caption("完成率分母僅計目前已保存的回答；若模擬校準未匯入全部10題，請先完成匯入。")
    else:
        st.caption("完成率分母為本次題庫及已保存題目的聯集，包含待測試題目。")
    submitted = sum(r["已評題數"] for r in completed)
    target = len(queue)*len(chosen)
    full = sum(r["已提交人數"]==len(chosen) for r in detail if r["metric"]=="accuracy_score")
    c1,c2,c3 = st.columns(3)
    c1.metric("評分紀錄", f"{submitted}/{target}")
    c2.metric("評分完成率", f"{submitted/target:.1%}" if target else "—")
    c3.metric("所有選定人員皆已評", f"{full}/{len(queue)}")
    st.dataframe(pd.DataFrame(completed).round(1), hide_index=True, use_container_width=True)
    st.markdown("#### 各組員平均評分")
    st.caption("各人以自己的有效題目計算；分母不同時不可直接推論評分寬嚴。百分比以 0–100 顯示。")
    av = pd.DataFrame(averages)
    st.dataframe(av.round(1), hide_index=True, use_container_width=True)
    for columns,title in [
        (["回答正確性（分）","引用正確性（分）"],"回答與引用平均分數（分）"),
        (["處置符合性（%）","幻覺判斷（%）"],"處置符合率與幻覺判定率（%）")
    ]:
        st.caption(title)
        if av[columns].notna().any().any():
            st.bar_chart(av.set_index("評分人員")[columns])
        else: st.info("尚無有效評分。")
    if len(chosen)<2:
        st.warning("至少選擇兩位評分者才能計算一致率；目前只顯示完成度與個人平均。")
    st.markdown("#### 一致性指標")
    st.caption("僅所有選定人員皆有有效評分的題目納入分母；不適用、無法判定與未評分不計入。分數差≤25為容許一致（含完全一致），≥50為重大分歧；分類判斷不一致即列複核。")
    st.dataframe(pd.DataFrame(summary).round(1), hide_index=True, use_container_width=True)
    metric = st.selectbox("熱力圖指標", list(METRICS), format_func=METRICS.get, key=f"agree_metric_{context}")
    rows = pd.DataFrame([r for r in detail if r["metric"]==metric])
    reviewer_cols = [f"評分｜{m}" for m in chosen]
    heat = rows[["題號"]+reviewer_cols].set_index("題號").astype(str)
    st.caption("熱力圖：灰色代表未評分或不適用／無法判定；「0」為已給0分，並非缺值。")
    st.markdown(heatmap_html(heat), unsafe_allow_html=True)
    st.markdown("#### 共同複核｜重大分歧題目")
    mode = st.radio("篩選", ["重大分歧", "所有分歧", "有效評分不足", "全部題目"], horizontal=True, key=f"agree_filter_{context}")
    filter_rows = rows
    if mode == "重大分歧": filter_rows = rows[rows["已觀察重大分歧"]]
    elif mode == "所有分歧": filter_rows = rows[rows["已觀察分歧"]]
    elif mode == "有效評分不足": filter_rows = rows[~rows["可比較"]]
    st.caption("複核列表亦呈現部分評分者之間已出現的分歧，但未達全員有效的題目不列入一致率。")
    cols = ["題號","分類","比較狀態","有效評分人數"]+reviewer_cols
    if metric in SCORE_METRICS: cols += ["最大分差"]
    shown=filter_rows[cols].copy()
    shown[reviewer_cols]=shown[reviewer_cols].astype(str)
    st.dataframe(shown,hide_index=True,use_container_width=True)
    if len(filter_rows):
        qid = st.selectbox("查看評分理由", filter_rows["題號"].tolist(), key=f"agree_reason_{context}_{metric}_{mode}")
        rid = queue[qid].get("result_id")
        notes=[{"組員":r["reviewer_id"],"主要錯誤":r.get("error_type"),"評分理由":r.get("reviewer_note")} for r in reviews if r["result_id"]==rid and r["reviewer_id"] in chosen]
        st.dataframe(pd.DataFrame(notes,columns=["組員","主要錯誤","評分理由"]),hide_index=True,use_container_width=True)
    def export(label, data, suffix):
        csv=pd.DataFrame(data).copy()
        for key,val in reversed(list({"project_id":project,"test_run_id":run,"test_method":method,"data_type":"demo" if project=="demo" else "real","reviewers":"、".join(chosen),"scope":"全部人工評分（非正式品質驗證）"}.items())):
            csv.insert(0,key,val)
        st.download_button(label,csv.to_csv(index=False).encode("utf-8-sig"),f"{context}_{suffix}.csv",key=f"agree_csv_{context}_{suffix}")
    export("匯出評分完成度 CSV", completed, "completion")
    export("匯出組員平均評分 CSV", averages, "reviewer_mean")
    export("匯出一致性指標 CSV", summary, "agreement_summary")
    export("匯出逐題一致性分析 CSV", detail, "agreement_detail")
