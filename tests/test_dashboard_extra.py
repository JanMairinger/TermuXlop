# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch, Mock
from termuxlop import dashboard_extra as extra, monitor, control

def profile(i):
    return dict(name="server-"+str(i),host="192.0.2."+str(i+1),user="test",port=22,key="")

class C:
    A_BOLD=1
    A_REVERSE=2

class Window:
    def __init__(self,h,w):
        self.h,self.w=h,w
    def getmaxyx(self):
        return self.h,self.w

class ExtraTests(unittest.TestCase):
    def test_health(self):
        for data,expected in (({},"UNKNOWN"),({"state":"AUTH","disk_pct":99},"UNKNOWN"),
                              ({"state":"ONLINE","cpu_pct":0},"PARTIAL"),
                              ({"state":"ONLINE","cpu_pct":0,"memory_pct":30,"disk_pct":72},"OK"),
                              ({"state":"ONLINE","disk_pct":80},"WARNING"),
                              ({"state":"ONLINE","disk_pct":90},"CRITICAL")):
            self.assertEqual(extra.health(data)[0],expected)
    def test_event_log_bounded_no_error_text(self):
        p=profile(0)
        state={}
        cache={monitor.identity(p):{"state":"AUTH","checked":123,"error":"private diagnostic"}}
        for _ in range(50):
            extra.record(state,[p],cache)
        self.assertEqual(len(state["events"]),40)
        self.assertNotIn("private diagnostic",str(state))
    def test_agent_snapshot(self):
        p=profile(0)
        state={}
        agent=Mock(owned=True)
        agent.status.return_value=(True,[(1,p["name"],"UNLOCKED")])
        extra.key_snapshot(state,agent,[p])
        self.assertEqual(state["keys"][monitor.identity(p)],"UNLOCKED")
        self.assertEqual(state["agent_status"],"PRIVATE")
        agent.unlock.assert_not_called()
    def test_detail_labels(self):
        rows=monitor.detail_rows(profile(0),dict(state="ONLINE",checked=123,memory_total=1048576),"cs")
        self.assertIn(("RAM využito / celkem","N/A / 1.00 GiB"),rows)
    def test_full_and_compact_layout(self):
        profiles=[profile(0),profile(1)]
        cache={monitor.identity(p):dict(state="ONLINE",cpu_pct=1,memory_pct=20,disk_pct=81,
                                        cores=8,memory_total=1048576,checked=123) for p in profiles}
        state={}
        extra.record(state,profiles,cache)
        for h,w in ((14,80),(20,42),(24,42),(30,70),(50,98)):
            calls=[]
            win=Window(h,w)
            def put(win,y,x,text,attr=0):
                self.assertGreaterEqual(y,0)
                self.assertLess(y,h-2)
                self.assertLessEqual(x+len(text),w-1)
                calls.append(text)
            def bar(win,y,text,p,c):
                put(win,y,0,text[:w-1])
            with patch.object(control.bios,"put",side_effect=put),patch.object(control.bios,"bar",side_effect=bar):
                control.draw_dashboard(win,"cs",profiles,cache,0,{},C,state)
            if h==50:
                for label in ("STAV PROSTŘEDKŮ","INFORMACE O SERVERECH","STAV SPOJENÍ","UDÁLOSTI / RELACE"):
                    self.assertTrue(any(label in t for t in calls),label)
