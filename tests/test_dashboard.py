# SPDX-License-Identifier: GPL-3.0-only
import unittest
from unittest.mock import patch
from termuxlop import control, monitor

def profile(i):
    return dict(name=f"server-{i}",host=f"192.0.2.{i+1}",user="test",port=22,key="")

class Window:
    def __init__(self,h,w):
        self.h,self.w=h,w
        self.calls=[]
    def getmaxyx(self):
        return self.h,self.w

class C:
    A_BOLD=1
    A_REVERSE=2

class DashboardTests(unittest.TestCase):
    def test_two_hosts_at_phone_dimensions(self):
        for h,w in ((24,42),(20,65),(14,80),(50,98)):
            cap,first,end,cols=control.dashboard_layout(h,w,2)
            self.assertEqual((first,end),(0,2))
            self.assertGreaterEqual(cap,2)

    def test_layout_bounds_and_paging(self):
        for h in range(14,55):
            for w in (25,40,67,68,95):
                for n in (1,2,5,33):
                    for selected in (0,n-1):
                        cap,first,end,cols=control.dashboard_layout(h,w,n,selected)
                        self.assertTrue(first<=selected<end)
                        self.assertLessEqual(end-first+5*((end-first+cols-1)//cols),h-7)
                        self.assertLessEqual(end-first,cap)

    def test_render_both_and_keep_missing_distinct(self):
        profiles=[profile(0),profile(1)]
        cache={monitor.identity(profiles[0]):dict(state="ONLINE",cpu_pct=0,memory_pct=19,disk_pct=72),
               monitor.identity(profiles[1]):dict(state="AUTH",cpu_pct=99)}
        win=Window(24,70)
        def put(win,y,x,text,attr=0):
            self.assertGreaterEqual(y,0)
            self.assertLess(y,win.h-2)
            self.assertLessEqual(x+len(text),win.w-1)
            win.calls.append((y,x,text,attr))
        with patch("termuxlop.control.bios.put",side_effect=put), \
             patch("termuxlop.control.bios.bar",side_effect=lambda win,y,text,p,c: put(win,y,0,text)):
            control.draw_dashboard(win,"cs",profiles,cache,0,{"green":4,"red":8},C)
        strings=[s for _,_,s,_ in win.calls]
        self.assertTrue(any("server-0 |" in s for s in strings))
        self.assertTrue(any("server-1 |" in s for s in strings))
        self.assertTrue(any("0%" in s for s in strings))
        self.assertTrue(any("N/A" in s for s in strings))
        self.assertFalse(any("99%" in s for s in strings))

    def test_meter_colors(self):
        self.assertEqual([control.meter_color(x) for x in (None,0,79,80,89,90,100)],
                         ["gray","green","green","amber","amber","red","red"])
