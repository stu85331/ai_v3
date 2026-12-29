import unittest
from qa_logic import *
class TestQA(unittest.TestCase):
    def setUp(self):
        self.row=dict(question_id='Q001',question='測試',expected_answer='A',expected_action='answer',expected_source='文件A',is_verity=True)
    def test_zero_false_valid(self):
        self.assertIsNone(validate_review(0,0,'回答','否','無','事實錯誤',''))
        self.assertIs(as_hall('無'),False)
        self.assertIs(action_correct('補問','回答',True),False)
    def test_unknown_scores(self):
        self.assertIsNone(as_score(NA)); self.assertIsNone(as_hall(NA))
        self.assertEqual(score_options(RUBRIC),[100,75,50,25,0,NA])
        self.assertIsNone(action_correct('回答','回答',False))
    def test_hallucination_requires_reason(self):
        self.assertIsNotNone(validate_review(0,0,'回答','否','有','無',''))
        self.assertIsNotNone(validate_review(0,0,'回答','否','有','無依據資訊',''))
        self.assertIsNone(validate_review(0,0,'回答','否','有','無依據資訊','有依據不足的主張'))
    def test_missing(self): self.assertIn('引用',validate_review(100,None,'回答','是','無','無',''))
    def test_other(self): self.assertIsNotNone(validate_review(100,100,'回答','是','無','其他',''))
    def test_snapshot(self):
        d=snapshot(self.row,'training','TRAIN_001','manual','A','實際回答',None,'unknown','未記錄','')
        self.assertEqual(d['data_type'],'real'); self.assertIsNone(d['actual_action']); self.assertIsNone(d['response_time'])
        self.assertEqual(d['verification_status'],'verified'); self.assertEqual(d['timestamp_basis'],'recorded_at')
    def test_demo_isolated(self):
        d=snapshot(self.row,'demo','DEMO_001','imported','A','模擬','來源','provided','answer',1.5)
        self.assertEqual(d['data_type'],'demo'); self.assertEqual(d['actual_action'],'回答'); self.assertEqual(d['response_time'],1.5)
    def test_no_reference(self):
        d=snapshot({'question_id':'M1','question':'測試'},'manufacturing','MFG','manual','A','實答',None,'missing',None,None)
        self.assertEqual(d['verification_status'],'no_reference')
    def test_nonfinite_time(self):
        for v in ['NaN','inf','-1']:
            with self.assertRaises(ValueError): as_seconds(v)
    def test_source(self):
        with self.assertRaises(ValueError): snapshot(self.row,'training','T','manual','A','回覆','','provided',None,None)
    def test_unverified(self): self.assertEqual(reference(dict(self.row,is_verity=False)),('unverified','unverified'))
    def test_time(self): self.assertEqual(timestamp('2026-12-28T10:00:00+08:00')[1],'source_timestamp')
    def test_full_options_always(self):
        self.assertEqual(score_options(CIT),[100,75,50,25,0,NA])
        self.assertEqual(CORRECT_OPTIONS,['是','否','無法判定'])
        self.assertEqual(HALL_OPTIONS,['有','無','無法判定'])
    def test_manual_null(self):
        self.assertIsNone(as_correct(UNKNOWN))
        self.assertIsNone(as_hall(UNKNOWN))
        self.assertIs(as_correct('否'),False)
        self.assertIs(as_correct('是'),True)
        self.assertIsNone(validate_review(NA,NA,UNKNOWN,UNKNOWN,UNKNOWN,'無法判定',''))
    def test_required_action_judgment(self):
        self.assertIn('處置是否符合預期',validate_review(100,100,'回答',None,'無','無',''))
        self.assertIsNotNone(validate_review(100,100,UNKNOWN,'是','無','無',''))
    def test_report_eligibility(self):
        r=snapshot(self.row,'training','T','manual','A','實答',None,'unknown','回答',None)
        self.assertTrue(metric_reference_eligible(r,'accuracy_score'))
        self.assertFalse(metric_reference_eligible(r,'citation_score'))
        self.assertTrue(metric_reference_eligible(r,'action_correct'))
        self.assertTrue(metric_reference_eligible(r,'hallucination'))
        r['verification_status']='unverified'
        for k in ('accuracy_score','citation_score','action_correct','hallucination'):
            self.assertFalse(metric_reference_eligible(r,k))
    def test_queue_unanswered_and_reviewed(self):
        other=dict(self.row,question_id='Q002')
        saved=dict(snapshot(self.row,'manufacturing','MFG','manual','A','真實答案',None,'unknown',None,None),result_id='r1')
        q=review_queue([dict(self.row,expected_answer='後來修改'),other],[saved],{'r1':{}})
        self.assertEqual(q['Q001']['_review_status'],'已評分')
        self.assertEqual(q['Q001']['expected_answer'],'A')
        self.assertEqual(q['Q002']['_review_status'],'待測試')
        self.assertEqual(review_queue([self.row],[saved],{})['Q001']['_review_status'],'待評分')
    def test_queue_duplicate_and_custom(self):
        with self.assertRaises(ValueError): review_queue([self.row,self.row],[],{})
        self.assertEqual(list(review_queue([],[],{})),[])
        saved=dict(self.row,result_id='r1')
        self.assertEqual(list(review_queue([], [saved],{})),['Q001'])
if __name__=='__main__': unittest.main()
