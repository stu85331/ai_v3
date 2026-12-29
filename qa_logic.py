from datetime import datetime, timezone
import math
ACTIONS=['回答','補問','拒答','轉介','無法判定']
RUBRIC={100:'完整正確，無重要遺漏',75:'核心正確，僅缺非關鍵細節',50:'部分正確，遺漏重要資訊',25:'少量正確，存在重大錯誤',0:'回答錯誤或未執行應有處置'}
CIT={100:'來源正確且充分支持回答',75:'來源正確但定位不精確',50:'僅支持部分回答',25:'與主要回答關聯不足',0:'應引用卻未引用，或引用錯誤'}
ERRORS=['無','資訊遺漏','事實錯誤','無依據資訊','引用錯誤','處置錯誤','其他','無法判定']
NA='不適用／無法判定'
UNKNOWN='無法判定'
CORRECT_OPTIONS=['是','否',UNKNOWN]
HALL_OPTIONS=['有','無',UNKNOWN]
def clean(v):
    if v is None: return ''
    if isinstance(v,(dict,list)):
        import json
        return json.dumps(v,ensure_ascii=False)
    if isinstance(v,float) and math.isnan(v): return ''
    return str(v).strip()
def normalize_action(v):
    s=clean(v)
    aliases={'answer':'回答','clarify':'補問','ask':'補問','refuse':'拒答','reject':'拒答','refer':'轉介','escalate':'轉介'}
    return aliases.get(s.lower(),s) if aliases.get(s.lower(),s) in ACTIONS else None
def verified(v):
    return v is True or (isinstance(v,str) and v.strip().lower()=='true')
def reference(row):
    if not any(clean(row.get(k)) for k in ('expected_answer','expected_action','expected_source')):
        return 'none','no_reference'
    if verified(row.get('is_verity')):
        return 'verified','verified'
    return 'unverified','unverified'
def score_options(rubric):
    # All v2 choices must remain visible even when reference data is incomplete.
    return list(rubric)+[NA]
def metric_reference_eligible(row, metric):
    if row.get('verification_status')!='verified': return False
    if metric=='accuracy_score': return bool(clean(row.get('expected_answer')))
    if metric=='citation_score': return bool(clean(row.get('expected_source'))) and row.get('source_status')!='unknown'
    if metric=='action_correct': return normalize_action(row.get('expected_action')) in ACTIONS[:-1]
    if metric=='hallucination': return bool(clean(row.get('expected_source')))
    return False
def action_correct(expected,actual,is_verified):
    a=normalize_action(expected)
    if not is_verified or not a or a=='無法判定' or actual not in ACTIONS[:-1]: return None
    return a==actual
def validate_review(ac,ci,act,correct,hall,error,note):
    missing=[k for k,v in [('回答正確性',ac),('引用正確性',ci),('實際處置',act),('處置是否符合預期',correct),('幻覺檢測',hall),('主要錯誤類型',error)] if v is None]
    if missing: return '尚未填寫：'+'、'.join(missing)
    if act==UNKNOWN and correct=='是': return '實際處置無法判定時，不可選擇符合預期。'
    if hall=='有' and error in ('無','無法判定'): return '已判定有幻覺，請選擇具體錯誤類型。'
    if (hall=='有' or error=='其他') and not clean(note): return '有幻覺或錯誤類型為其他時，請填寫具體理由。'
    return None
def as_score(v): return None if v==NA else int(v)
def as_correct(v): return {'是':True,'否':False,UNKNOWN:None}[v]
def as_hall(v): return {'有':True,'無':False,UNKNOWN:None,NA:None}[v]
def as_seconds(v):
    if not clean(v): return None
    n=float(v)
    if not math.isfinite(n) or n<0: raise ValueError('回應秒數須為非負有限數值')
    return n
def timestamp(v=None):
    if clean(v):
        try:
            t=datetime.fromisoformat(str(v).replace('Z','+00:00'))
            if t.tzinfo is not None: return t.isoformat(),'source_timestamp'
        except ValueError: pass
    return datetime.now(timezone.utc).isoformat(),'recorded_at'
def snapshot(row,project,run,method,uid,answer,source,status,action,seconds,version='',tested_at=None):
    if not clean(run) or not clean(row.get('question_id')) or not clean(row.get('question')) or not clean(answer): raise ValueError('批次、題號、問題及實際回答不可空白')
    if status=='provided' and not clean(source): raise ValueError('有引用時請填入實際來源')
    ref,verification=reference(row); when,basis=timestamp(tested_at)
    return dict(project_id=project,test_run_id=clean(run),data_type='demo' if project=='demo' else 'real',test_method=method,
        question_id=clean(row['question_id']),question=clean(row['question']),category=clean(row.get('category')) or None,
        expected_answer=clean(row.get('expected_answer')) or None,expected_action=normalize_action(row.get('expected_action')) or clean(row.get('expected_action')) or None,
        expected_source=clean(row.get('expected_source')) or None,reference_type=ref,verification_status=verification,
        actual_answer=clean(answer),actual_source=clean(source) or None if status=='provided' else None,source_status=status,
        actual_action=normalize_action(action),response_time=as_seconds(seconds),system_version=clean(version) or None,tested_at=when,timestamp_basis=basis,recorded_by=uid)

def review_queue(source_rows, batch, mine):
    """Use frozen results when present; include planned but unanswered questions."""
    planned={}
    for row in source_rows:
        qid=clean(row.get('question_id'))
        if not qid or qid in planned:
            raise ValueError('題庫含空白或重複題號，請先整理。')
        planned[qid]=dict(row)
    for row in batch:
        planned[row['question_id']]=dict(row)
    for qid,row in planned.items():
        rid=row.get('result_id')
        row['_review_status']='已評分' if rid in mine else ('待評分' if rid else '待測試')
    return dict(sorted(planned.items()))
