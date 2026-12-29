import streamlit as st
import pandas as pd
from supabase import create_client
from qa_logic import *
from qa_report import render_agreement
import re, logging

st.set_page_config(page_title='AI 客服品質評估 v3.3',page_icon='📋',layout='wide')
st.title('AI 智慧客服｜品質評估平台')
st.caption('v3.3｜製造業實測與模擬校準・評分一致性分析')
PROJECTS={'training':('原60題｜計畫申請客服','golden_dataset'),'demo':('10題｜模擬校準','golden_dataset_demo'),'manufacturing':('製造業｜客服實測','golden_dataset_manufacturing')}
METHODS={'manual':'手動貼上實際回答','imported':'讀取既有測試回答'}
REF={'verified':'已核對標準','unverified':'參考答案尚未驗證','none':'無標準答案'}
SOURCE={'provided':'有引用（已記錄）','missing':'應觀察但未出現引用','unknown':'未記錄／無法確認'}
def safe_error(e,where):
    code=str(getattr(e,'code','') or '')
    code=code if re.fullmatch(r'[A-Za-z0-9_-]{1,24}',code) else type(e).__name__
    logging.warning('%s: %s',where,code)
    st.error(f'{where}失敗（{code}）。請確認資料表、欄位或權限；不必更換金鑰。')
try:
    cfg=st.secrets['supabase']; url=cfg['url'].strip().rstrip('/'); key=cfg['server_key']
    members=list(st.secrets['team']['members'])
    if not url.startswith('https://') or '/' in url[8:] or not members or len(set(members))!=len(members): raise ValueError()
except Exception:
    st.error('請使用原本 v2.1 的 Secrets：supabase.url、server_key、team.members。'); st.stop()
if 'uid' not in st.session_state:
    st.info('僅限受邀組員使用。姓名選單不是身分驗證，請勿代替他人評分。')
    member=st.selectbox('評分人員',members,index=None)
    if st.button('開始使用',type='primary',disabled=member is None):
        st.session_state.uid=member; st.rerun()
    st.stop()
uid=st.session_state.uid
st.sidebar.write('評分人員：',uid)
if st.sidebar.button('切換人員'):
    st.session_state.clear(); st.rerun()
try: c=create_client(url,key)
except Exception as e: safe_error(e,'建立連線'); st.stop()
def fetch(table,filters=None,order='question_id',tie=None):
    rows=[]; start=0
    while True:
        q=c.table(table).select('*')
        for col,val in (filters or {}).items(): q=q.eq(col,val)
        q=q.order(order)
        if tie: q=q.order(tie)
        page=q.range(start,start+199).execute().data
        rows.extend(page)
        if len(page)<200: return rows
        start+=200
project=st.sidebar.selectbox('測試專案',list(PROJECTS),format_func=lambda x:PROJECTS[x][0])
label,default_table=PROJECTS[project]
table=cfg.get({'training':'training_table','demo':'demo_table','manufacturing':'manufacturing_table'}[project],default_table)
method=st.sidebar.radio('測試方式',list(METHODS),format_func=lambda x:METHODS[x],index=1 if project=='demo' else 0,key='method_'+project)
st.subheader(label)
if project=='demo': st.warning('模擬資料：僅用於平台功能驗收及評分者校準，不代表真實 AI 表現。')
else: st.caption('實測資料：請原樣保留真實客服回應；不得使用標準答案冒充 AI 回答。')
try: results=fetch('qa_test_results_v3',{'project_id':project,'test_method':method},'result_id')
except Exception as e: safe_error(e,'測試紀錄讀取'); st.info('請先在 Supabase 執行 setup_v3.sql。'); st.stop()
runs=sorted({r['test_run_id'] for r in results})
choice=st.sidebar.selectbox('測試批次', ['建立／輸入批次']+runs,index=1 if runs else 0,key=f'runpick_{project}_{method}')
if choice=='建立／輸入批次':
    default='DEMO_001' if project=='demo' else ('MFG_001' if project=='manufacturing' else 'TRAIN_001')
    run=st.sidebar.text_input('批次編號',default,key=f'runnew_{project}_{method}').strip()
else: run=choice
if not run: st.warning('請輸入批次編號。'); st.stop()
batch=[r for r in results if r['test_run_id']==run]
page=st.sidebar.radio('功能',['測試紀錄','逐題評分','我的評分紀錄','成果報表','評分手冊'],index=1 if project=='manufacturing' else 0)
st.caption(f'批次：{run}｜{METHODS[method]}')
if 'notice' in st.session_state: st.success(st.session_state.pop('notice'))
def record_answer(row, qid, origin):
    prefix=f'manual::{origin}::{project}::{run}::{qid}::'
    st.markdown('### 手動記錄客服實際回答')
    answer=st.text_area('實際回答（原樣貼上）',height=180,key=prefix+'answer')
    status=st.radio('引用來源狀態',list(SOURCE),format_func=lambda x:SOURCE[x],index=2,key=prefix+'source_status')
    actual_source=st.text_area('實際引用來源',disabled=status!='provided',key=prefix+'source')
    act=st.selectbox('系統實際處置（可待評分者判斷）',['未記錄']+ACTIONS,key=prefix+'act')
    seconds=st.text_input('回應時間（秒，未計時可留空）',key=prefix+'seconds')
    version=st.text_input('受測系統／版本（建議填寫）',key=prefix+'version')
    confirmed=st.checkbox('確認本回答屬於此專案與批次，且不是複製標準答案冒充實測',key=prefix+'confirm') if project!='demo' else st.checkbox('確認為模擬測試資料',key=prefix+'confirm')
    if st.button('儲存測試回答',type='primary',disabled=not confirmed):
        try: payload=snapshot(row,project,run,method,uid,answer,actual_source,status,act,seconds,version)
        except ValueError as e: st.warning(str(e))
        else:
            try:
                c.table('qa_test_results_v3').insert(payload).execute()
                st.session_state.notice=f'{qid} 已保存。可進行逐題評分。'
                if origin=='review': st.session_state['review_target']=(project,method,run,qid)
                st.rerun()
            except Exception as e: safe_error(e,'儲存測試回答')

def reference_panel(row):
    st.markdown('##### 標準／參考答案')
    st.info(row.get('expected_answer') or '未提供')
    st.write('預期處置：',row.get('expected_action') or '未確認')
    st.write('標準來源：',row.get('expected_source') or '未提供')

def response_panel(row):
    st.markdown('##### '+('模擬 AI 回答' if project=='demo' else 'AI 實際回答'))
    st.write(row['actual_answer'])
    st.write('引用：',SOURCE[row['source_status']])
    st.write(row.get('actual_source') or '未提供')
    st.write('系統處置：',row.get('actual_action') or '未記錄')
    st.write('回應秒數：',row['response_time'] if row.get('response_time') is not None else '未計時')

def coverage(queue, mine, reviews, scope_known):
    n=len(queue)
    assessed=len({r['result_id'] for r in reviews})
    cols=st.columns(4)
    cols[0].metric('題數' if scope_known else '已保存範圍',n)
    cols[1].metric('已保存回答',f'{len(batch)}/{n}')
    cols[2].metric('我的已評題數',f'{len(mine)}/{n}')
    cols[3].metric('至少一人已評',f'{assessed}/{n}')
    if not scope_known:
        st.caption('分母僅為此批次已保存的回答；不代表全部預定測試題數。')
    elif method=='manual':
        st.caption('分母為目前題庫與此批次既有題目的聯集；請在同一測試批次保持題庫固定。')
    if n:
        st.progress(len(mine)/n,text=f'我的評估進度：{len(mine)} / {n} 題')

if page=='測試紀錄':
    st.metric('此批次已保存回答',len(batch))
    try: source_rows=fetch(table,order='question_id',tie='run_id' if project=='demo' else None)
    except Exception as e:
        source_rows=[]; safe_error(e,'題庫讀取')
        if project!='manufacturing': st.stop()
        st.info('製造業可先手動新增題目，不需要等待300題匯入。')
    if method=='imported':
        src_runs=sorted({clean(r.get('run_id')) or 'baseline' for r in source_rows})
        if not src_runs: st.info('來源題庫尚無資料。'); st.stop()
        src_run=st.selectbox('來源批次',src_runs)
        incoming=[r for r in source_rows if (clean(r.get('run_id')) or 'baseline')==src_run and clean(r.get('actual_answer'))]
        st.write(f'來源中有實際回答：{len(incoming)} 題')
        if not incoming: st.info('尚未取得實際回答，請改用手動貼上模式。'); st.stop()
        if len({clean(r.get('question_id')) for r in incoming})!=len(incoming): st.error('本來源批次題號重複，請先整理。'); st.stop()
        st.caption('僅新增尚未保存的題目，不覆蓋已評分的回答。若來源、版本不同請建立新批次。')
        if st.button('匯入此批次回答',type='primary'):
            existing={r['question_id'] for r in batch}; count=0
            try:
                if project=='demo':
                    # Demo rows were copied from the previous verified dataset, but SQL did not carry is_verity.
                    st.info('模擬題庫未攜帶核對欄位者將保留未核對狀態，請以手動校準、非正式分數解讀。')
                payload=[]
                for r in incoming:
                    if clean(r.get('question_id')) in existing: continue
                    # The demo generator copied standard data from golden_dataset; confirm against live verified source when possible.
                    r=dict(r)
                    if project=='demo' and not verified(r.get('is_verity')):
                        originals=c.table(cfg.get('training_table','golden_dataset')).select('*').eq('question_id',r['question_id']).limit(2).execute().data
                        if len(originals)==1 and verified(originals[0].get('is_verity')) and all(clean(originals[0].get(k))==clean(r.get(k)) for k in ('question','expected_answer','expected_action','expected_source')):
                            r['is_verity']=True
                    payload.append(snapshot(r,project,run,method,uid,r['actual_answer'],r.get('actual_source'),'provided' if clean(r.get('actual_source')) else ('missing' if project=='demo' else 'unknown'),r.get('actual_action'),r.get('response_time'),r.get('system_version') or src_run,r.get('tested_at')))
                for i in range(0,len(payload),100):
                    c.table('qa_test_results_v3').insert(payload[i:i+100]).execute(); count+=len(payload[i:i+100])
                st.session_state.notice=f'新增 {count} 筆測試紀錄。請前往逐題評分。'; st.rerun()
            except Exception as e: safe_error(e,'匯入回答'); st.warning(f'已完成 {count} 筆；重新整理可確認已保存資料。')
    else:
        ids={clean(r.get('question_id')):r for r in source_rows if clean(r.get('question_id'))}
        if len(ids)!=len(source_rows): st.warning('題庫含重複或空題號；請選用唯一題號來源。'); ids={}
        custom=project=='manufacturing' and st.checkbox('手動新增製造業題目（不寫回原題庫）',value=not bool(ids))
        if custom:
            qid=st.text_input('題號（例如 M001）').strip()
            question=st.text_area('使用者提問'); category=st.text_input('分類')
            expected=st.text_area('參考答案（可留空）'); expected_action=st.selectbox('預期處置', ['未確認']+ACTIONS[:-1]); expected_source=st.text_area('參考來源（文件／頁碼，可留空）')
            row=dict(question_id=qid,question=question,category=category,expected_answer=expected,expected_action=None if expected_action=='未確認' else expected_action,expected_source=expected_source,is_verity=False)
            st.caption('手動建立的新題目尚無人工核對標記，正式正確性與幻覺分數不列入。')
        elif ids:
            qid=st.selectbox('選擇題目',list(ids),format_func=lambda x:x+'｜'+clean(ids[x].get('question'))[:70])
            row=ids[qid]
            st.info(clean(row.get('question')))
            with st.expander('標準答案與參考來源',expanded=False):
                st.write(clean(row.get('expected_answer')) or '未提供'); st.write('預期處置：',clean(row.get('expected_action')) or '未提供'); st.write('標準來源：',clean(row.get('expected_source')) or '未提供')
            st.caption(REF[reference(row)[0]])
        else: st.info('尚無可選題目。'); st.stop()
        if any(r['question_id']==qid for r in batch): st.info('此題已有固定測試回答；請切換至逐題評分，重測須另建批次。'); st.stop()
        record_answer(row,qid,'record')
    if batch:
        st.dataframe(pd.DataFrame(batch)[['question_id','question','system_version','response_time','recorded_by']],hide_index=True)
elif page=='評分手冊':
    st.write('以原始文件為準，不因文字不同扣分。所有題目均顯示完整人工評分選項。若缺乏判斷依據，請選擇無法判定；未核對題目的人工分數僅作觀察，不可宣稱正式品質成效。')
    st.table(pd.DataFrame({'分數':list(RUBRIC),'回答正確性':list(RUBRIC.values()),'引用正確性':list(CIT.values())}))
    st.write('有幻覺或錯誤類型「其他」時必填具體理由。不適用／無法判定以 NULL 儲存，不納入分母；報表可切換全部人工評分或僅有核對依據的評分。')
else:
    ids={r['result_id']:r for r in batch}
    try:
        # Paging is stable across reviewers; only selected batch is used below.
        reviews=[r for r in fetch('qa_reviews_v3',order='result_id',tie='reviewer_id') if r['result_id'] in ids] if ids else []
    except Exception as e: safe_error(e,'評分紀錄讀取'); st.stop()
    mine={r['result_id']:r for r in reviews if r['reviewer_id']==uid}
    planned=[]
    scope_known=False
    if method=='manual' and page in ('逐題評分','成果報表'):
        try:
            planned=fetch(table,order='question_id')
            # Demo has multiple source batches; its manual mode keeps the saved scope.
            if project=='demo': planned=[]
            else: scope_known=bool(planned)
            queue=review_queue(planned,batch,mine)
        except ValueError as e:
            st.warning(str(e)); scope_known=False; queue=review_queue([],batch,mine)
        except Exception as e:
            safe_error(e,'題庫讀取'); scope_known=False; queue=review_queue([],batch,mine)
    else:
        queue=review_queue([],batch,mine)
    if page=='逐題評分':
        coverage(queue,mine,reviews,scope_known)
        if not queue:
            st.info('尚無可顯示題目。請先在測試紀錄匯入回答或新增題目。'); st.stop()
        target=st.session_state.pop('review_target',None)
        target_qid=target[3] if target and tuple(target[:3])==(project,method,run) else None
        status_key=f'status_{project}_{method}_{run}'
        if target_qid:
            st.session_state[status_key]='待處理'
        status=st.radio('題目狀態',['待處理','待測試','待評分','已評分','全部'],horizontal=True,key=status_key)
        cats=sorted({clean(r.get('category')) or '未分類' for r in queue.values()})
        selected_cats=st.multiselect('問題分類',cats,key=f'cats_{project}_{method}_{run}')
        options=[qid for qid,r in queue.items() if (status=='全部' or (status=='待處理' and r['_review_status']!='已評分') or status==r['_review_status']) and (not selected_cats or (clean(r.get('category')) or '未分類') in selected_cats)]
        if not options: st.info('沒有符合條件的題目。可切換題目狀態或分類。'); st.stop()
        question_key=f'question_{project}_{method}_{run}_{status}'
        if target_qid in options: st.session_state[question_key]=target_qid
        qid=st.selectbox('選擇題目',options,format_func=lambda x:x+'｜'+clean(queue[x].get('question'))[:70]+'（'+queue[x]['_review_status']+'）',key=question_key)
        r=queue[qid]
        rid=r.get('result_id')
        prev=mine.get(rid,{})
        st.markdown('#### '+r['question'])
        st.caption('分類：'+(clean(r.get('category')) or '未分類')+'｜'+REF[r['reference_type'] if rid else reference(r)[0]])
        st.caption('題目狀態：'+r['_review_status'])
        a,b=st.columns(2)
        with a: reference_panel(r)
        with b:
            if rid: response_panel(r)
            else:
                st.info('尚未保存客服回答。請將此題送至實際客服，再貼上完整回答。')
        if not rid:
            record_answer(r,qid,'review')
            st.info('保存回答後即可在本頁進行七項評分。評分前須先保存實測回答。')
            st.stop()
        if prev: st.success('此題已有你的評分紀錄，可修改後再儲存。')
        st.markdown('### 人工品質評分')
        is_ver=r['verification_status']=='verified'
        pre=f'rev32::{uid}::{rid}::'
        def idx(opts,k,transform=lambda x:x):
            if k not in prev: return None
            v=transform(prev[k]); return opts.index(v) if v in opts else None
        def score_index(opts,k): return idx(opts,k,lambda x:NA if x is None else x)
        lacking=[label for metric,label in [('accuracy_score','回答正確性'),('citation_score','引用正確性'),('action_correct','處置符合性'),('hallucination','幻覺判斷')] if not metric_reference_eligible(r,metric)]
        if lacking:
            st.warning('部分評估缺少已核對依據：'+'、'.join(lacking)+'。仍可人工選擇；若無法判斷，請選「不適用／無法判定」。缺少核對依據的分數只列入全部人工評分，不列入有核對依據的統計。')
        acopts=score_options(RUBRIC)
        ciopts=score_options(CIT)
        ac=st.radio('1. 回答正確性',acopts,index=score_index(acopts,'accuracy_score'),format_func=lambda x:x if x==NA else f'{x} 分｜{RUBRIC[x]}',key=pre+'ac')
        ci=st.radio('2. 引用正確性',ciopts,index=score_index(ciopts,'citation_score'),format_func=lambda x:x if x==NA else f'{x} 分｜{CIT[x]}',key=pre+'ci')
        act=st.radio('3. 實際處置方式',ACTIONS,index=idx(ACTIONS,'actual_action'),horizontal=True,key=pre+'act')
        correct_choice=st.radio('4. 處置是否符合預期',CORRECT_OPTIONS,index=idx(CORRECT_OPTIONS,'action_correct',lambda x:UNKNOWN if x is None else ('是' if x else '否')),horizontal=True,key=pre+'correct')
        suggestion=action_correct(r.get('expected_action'),act,is_ver)
        if suggestion is not None: st.caption('依已核對的預期處置比對：'+('相符' if suggestion else '不相符')+'。請依實際回答自行選擇。')
        hall=st.radio('5. 是否有無依據的事實主張（幻覺）？',HALL_OPTIONS,index=idx(HALL_OPTIONS,'hallucination',lambda x:UNKNOWN if x is None else ('有' if x else '無')),horizontal=True,key=pre+'hall')
        # Use separate key when options change; incompatible old choice cannot leak.
        errs=[e for e in ERRORS if e not in ('無','無法判定')] if hall=='有' else ERRORS
        error=st.selectbox('6. 主要錯誤類型',errs,index=idx(errs,'error_type'),key=pre+'err_'+str(hall=='有'))
        note=st.text_area('7. 評分理由／改善建議',value=prev.get('reviewer_note',''),key=pre+'note',help='有幻覺或其他錯誤時必填，其餘選填。')
        issue=validate_review(ac,ci,act,correct_choice,hall,error,note)
        if issue: st.warning(issue)
        else: st.info('評分完整，可以儲存。')
        if st.button('儲存評分',type='primary',key=pre+'save'):
            if issue: st.error(issue)
            else:
                payload=dict(result_id=rid,reviewer_id=uid,accuracy_score=as_score(ac),citation_score=as_score(ci),actual_action=act,action_correct=as_correct(correct_choice),hallucination=as_hall(hall),error_type=error,reviewer_note=note.strip(),updated_at=datetime.now(timezone.utc).isoformat())
                try:
                    c.table('qa_reviews_v3').upsert(payload,on_conflict='result_id,reviewer_id').execute()
                    st.session_state.notice='已儲存題目 '+r['question_id']; st.rerun()
                except Exception as e: safe_error(e,'儲存評分')
    else:
        if page=='成果報表':
            coverage(queue,mine,reviews,scope_known)
            assessed_ids={r['result_id'] for r in reviews}
            if queue:
                track=pd.DataFrame([{'題號':qid,'分類':clean(r.get('category')) or '未分類','已保存回答':bool(r.get('result_id')),'至少一人已評':r.get('result_id') in assessed_ids,'我的評分':r.get('result_id') in mine} for qid,r in queue.items()])
                summary=track.groupby('分類').agg(題數=('題號','count'),已保存回答=('已保存回答','sum'),已評題數=('至少一人已評','sum'))
                st.subheader('各類問題測試進度')
                st.dataframe(summary.reset_index(),hide_index=True)
                st.download_button('匯出測試進度 CSV',track.to_csv(index=False).encode('utf-8-sig'),f'{project}_{run}_progress.csv')
        if not reviews:
            st.info('尚無評分；品質指標待評分後呈現。')
            if page=='成果報表':
                render_agreement(queue,reviews,members,project,run,method,scope_known)
            st.stop()
        df=pd.DataFrame(reviews).merge(pd.DataFrame(batch),on='result_id',suffixes=('','_recorded'))
        metrics=['accuracy_score','citation_score','action_correct','hallucination']
        for k in metrics: df[k]=pd.to_numeric(df[k],errors='coerce')
        if page=='我的評分紀錄':
            df=df[df.reviewer_id==uid]
            st.dataframe(df[['question_id','accuracy_score','citation_score','action_correct','hallucination','error_type','reviewer_note','updated_at']],hide_index=True)
            st.download_button('匯出我的評分 CSV',df.to_csv(index=False).encode('utf-8-sig'),'my_reviews_v3.csv')
        else:
            st.caption('僅統計目前專案、批次及測試方式。每題先平均評分者，再對可評估題目平均；NULL 不納入分母。非仲裁結果。')
            view=st.radio('品質分數統計範圍',['全部人工評分（含未核對，供觀察）','僅有核對依據（正式評估參考）'],horizontal=True,key='report_scope_v31')
            report_df=df.copy()
            if view.startswith('僅'):
                for k in metrics:
                    eligible=report_df['result_id'].map(lambda rid:metric_reference_eligible(ids[rid],k))
                    report_df.loc[~eligible,k]=float('nan')
                st.caption('每項指標分別檢查其核對依據與資料完整性。模擬專案仍只供校準。')
            else:
                st.warning('包含未核對的人工判斷，僅供觀察；不可視為已驗證的 AI 品質成效。')
            g=report_df.groupby('result_id')[metrics].mean()
            cols=st.columns(5); cols[0].metric('已評回答',f'{len(g)}/{len(batch)}')
            for col,k,name in zip(cols[1:],metrics,['平均回答正確性','平均引用分數','處置正確率','幻覺判定率']):
                v=g[k].mean(); col.metric(name,'—' if pd.isna(v) else (f'{v:.1f} 分' if k.endswith('score') else f'{v:.1%}')); col.caption(f'可評估題數 {g[k].count()}')
            time=pd.to_numeric(pd.Series([r.get('response_time') for r in batch]),errors='coerce').dropna()
            st.metric('平均回應時間（模擬值'+'）' if project=='demo' else '平均回應時間（紀錄值）',f'{time.mean():.2f} 秒' if len(time) else '—'); st.caption(f'有計時 {len(time)}/{len(batch)} 題')
            bycat=g.reset_index().merge(pd.DataFrame(batch)[['result_id','category']],on='result_id'); bycat['category']=bycat.category.fillna('未分類')
            st.subheader('各類問題分數')
            bycat_summary=bycat.groupby('category')[['accuracy_score','citation_score']].mean()
            if bycat_summary.notna().any().any(): st.bar_chart(bycat_summary)
            else: st.info('目前範圍沒有可計算的分數。')
            st.subheader('逐題品質結果')
            detail=g.reset_index().merge(pd.DataFrame(batch)[['result_id','question_id','category','verification_status']],on='result_id')
            detail.insert(0,'project_id',project)
            detail.insert(1,'test_run_id',run)
            detail.insert(2,'data_type','demo' if project=='demo' else 'real')
            detail.insert(3,'test_method',method)
            detail.insert(4,'report_scope',view)
            detail['review_count']=detail['result_id'].map(df.groupby('result_id').reviewer_id.nunique())
            st.dataframe(detail[['question_id','category','verification_status','review_count']+metrics].rename(columns={'question_id':'題號','category':'分類','verification_status':'核對狀態','review_count':'評分人數','accuracy_score':'回答正確性','citation_score':'引用正確性','action_correct':'處置符合比例','hallucination':'幻覺判定比例'}).sort_values('題號'),hide_index=True)
            st.download_button('匯出逐題品質彙總 CSV',detail.to_csv(index=False).encode('utf-8-sig'),f'{project}_{run}_quality_summary.csv')
            render_agreement(queue,reviews,members,project,run,method,scope_known)
            st.subheader('評分差異｜共同複核')
            st.caption('此區及錯誤類型、CSV 保留全部人工評分，便於共同複核。')
            rows=[]
            for result_id, grp in df.groupby('result_id'):
                if grp.reviewer_id.nunique()<2: continue
                changes=[]
                for k,lab in zip(metrics,['回答正確性','引用','處置','幻覺']):
                    if grp[k].nunique(dropna=False)>1: changes.append(lab)
                if changes: rows.append({'題號':ids[result_id]['question_id'],'評分人數':grp.reviewer_id.nunique(),'差異項目':'、'.join(changes),'正確性分差':grp.accuracy_score.max()-grp.accuracy_score.min()})
            if rows: st.dataframe(pd.DataFrame(rows),hide_index=True)
            else: st.info('尚無跨評分者差異（或尚未多人複評）。')
            st.subheader('主要錯誤分布（評分紀錄次數）')
            errors=df[~df.error_type.isin(['無','無法判定'])].error_type.value_counts()
            if len(errors): st.bar_chart(errors)
            else: st.info('尚無已分類錯誤。')
            st.download_button('匯出完整評分 CSV',df.to_csv(index=False).encode('utf-8-sig'),'qa_reviews_v3.csv')
