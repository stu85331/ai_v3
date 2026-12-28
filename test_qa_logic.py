import unittest
from qa_logic import *
class TestQA(unittest.TestCase):
    def setUp(self):
        self.row=dict(question_id='Q001',question='測試',expected_answer='A',expected_action='answer',expected_source='文件A',is_verity=True)
    def test_zero_false_valid(self):
        self.assertIsNone(validate_review(0,0,'回答','無','事實錯誤',''))
        self.assertIs(as_hall('無'),False)
        self.assertIs(action_correct('補問','回答',True),False)
    def test_unknown_scores(self):
        self.assertIsNone(as_score(NA)); self.assertIsNone(as_hall(NA))
        self.assertEqual(score_options(False,RUBRIC),[NA])
        self.assertIsNone(action_correct('回答','回答',False))
    def test_hallucination_requires_reason(self):
        self.assertIsNotNone(validate_review(0,0,'回答','有','無',''))
        self.assertIsNotNone(validate_review(0,0,'回答','有','無依據資訊',''))
        self.assertIsNone(validate_review(0,0,'回答','有','無依據資訊','有依據不足的主張'))
    def test_missing(self): self.assertIn('引用',validate_review(100,None,'回答','無','無',''))
    def test_other(self): self.assertIsNotNone(validate_review(100,100,'回答','無','其他',''))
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
if __name__=='__main__': unittest.main()
