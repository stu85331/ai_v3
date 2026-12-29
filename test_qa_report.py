import unittest
from qa_report import analyze, valid_value, heatmap_html
import pandas as pd

class TestAgreement(unittest.TestCase):
    def setUp(self):
        self.members=['A','B','C']
        self.queue={f'M{i:03}':{'result_id':f'r{i}','category':'測試'} for i in range(1,11)}
        self.scores=[[100,100,100],[75,75,75],[50,75,50],[100,100,100],[25,50,25],[75,75,100],[0,50,25],[100,100,100],[50,50,50],[100,75,100]]
        self.reviews=[dict(result_id=f'r{i}',reviewer_id=m,accuracy_score=v,citation_score=v,action_correct=True,hallucination=False,actual_action='回答') for i,scores in enumerate(self.scores,1) for m,v in zip(self.members,scores)]
    def test_complete(self):
        c,a,d,s=analyze(self.queue,self.reviews,self.members)
        self.assertEqual([r['已評題數'] for r in c],[10]*3)
        self.assertEqual(s[0]['完全一致率 (%)'],50)
        self.assertEqual(s[0]['容許差異一致率 (%)'],90)
        self.assertEqual(s[0]['重大分歧率 (%)'],10)
        self.assertEqual(s[0]['平均最大分差'],15)
        self.assertEqual(s[2]['完全一致率 (%)'],100)
        self.assertEqual(a[0]['幻覺判斷（%）'],0)
    def test_unknown_is_not_zero_or_false(self):
        rows=[dict(r) for r in self.reviews]
        rows[0]['accuracy_score']=None
        rows[0]['hallucination']=None
        c,a,d,s=analyze(self.queue,rows,self.members)
        self.assertEqual(s[0]['有效比較題數'],9)
        self.assertEqual(s[3]['有效比較題數'],9)
        self.assertEqual(d[0]['無法判定或不適用人數'],1)
        self.assertEqual(d[0]['評分｜A'],'不適用／無法判定')
        self.assertEqual(c[0]['已評題數'],10)
        self.assertEqual(valid_value('accuracy_score',0),0)
        self.assertEqual(valid_value('hallucination',False),0)
    def test_pending_and_partial(self):
        rows=[r for r in self.reviews if not (r['result_id']=='r7' and r['reviewer_id']=='C')]
        self.queue['M011']={'category':'未測試'}
        c,a,d,s=analyze(self.queue,rows,self.members)
        self.assertEqual(c[2]['已評題數'],9)
        self.assertEqual(c[2]['題數'],11)
        self.assertEqual(s[0]['有效比較題數'],9)
        self.assertEqual(s[0]['重大分歧率 (%)'],0)
        row=next(r for r in d if r['題號']=='M007' and r['metric']=='accuracy_score')
        self.assertTrue(row['已觀察重大分歧'])
        self.assertFalse(row['可比較'])
        self.assertIsNone(row['重大分歧'])
        self.assertEqual(row['評分｜C'],'未評分')
    def test_empty_and_one_person(self):
        _,_,_,summary=analyze(self.queue,[],self.members)
        self.assertIsNone(summary[0]['完全一致率 (%)'])
        _,_,_,summary=analyze(self.queue,self.reviews,['A'])
        self.assertEqual(summary[0]['有效比較題數'],0)
    def test_selected_and_batch_scope(self):
        reviews=self.reviews+[dict(self.reviews[0],result_id='unrelated'),dict(self.reviews[0],reviewer_id='D')]
        c,a,d,s=analyze(self.queue,reviews,['A','B'])
        self.assertEqual(len(c),2)
        self.assertEqual([r['已評題數'] for r in c],[10,10])
        self.assertEqual(s[0]['有效比較題數'],10)
    def test_category_disagreement(self):
        self.reviews[0]['actual_action']='轉介'
        self.reviews[0]['action_correct']=False
        self.reviews[0]['hallucination']=True
        _,_,d,s=analyze(self.queue,self.reviews,self.members)
        self.assertEqual(s[2]['重大分歧率 (%)'],10)
        self.assertEqual(s[3]['重大分歧率 (%)'],10)
        self.assertEqual(s[4]['重大分歧率 (%)'],10)
    def test_heatmap_escape_and_zero(self):
        html=heatmap_html(pd.DataFrame({'評分｜<script>':['0','未評分']},index=['<test>','M2']))
        self.assertNotIn('<script>',html)
        self.assertIn('&lt;script&gt;',html)
        self.assertIn('&lt;test&gt;',html)
        self.assertIn('#F3BBBB',html)
        self.assertIn('#E5E7EB',html)
if __name__=='__main__': unittest.main()
