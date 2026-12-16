# SPDX-License-Identifier: GPL-3.0-only
import curses
import unittest
from unittest.mock import patch
from termuxlop import neon, control, monitor, banner, config
from termuxlop.__main__ import choose_theme


class Screen:
    def __init__(self, h, w):
        self.size = h, w
        self.rows = [[" "]*w for _ in range(h)]

    def getmaxyx(self):
        return self.size

    def addnstr(self, y, x, text, limit, attr):
        assert len(text) <= limit, text
        self.rows[y][x:x+len(text)] = text

    def __str__(self):
        return "\n".join(map("".join, self.rows))


class NeonTests(unittest.TestCase):
    def test_sizes(self):
        profiles = [dict(name=f"Node {i}",host="example.org",user="test",port=22,key="") for i in range(9)]
        cache = {monitor.identity(profiles[-1]):dict(state="ONLINE",cpu_pct=91,checked=100)}
        for h,w in [(14,27),(20,38),(24,55),(24,72),(40,120)]:
            for lang in ("cs","en"):
                tabs = control.tabs(lang)
                for tab in range(len(tabs)):
                    win = Screen(h,w)
                    neon.draw(win,lang,"test",tabs,tab,[],{},0,{}, {},curses)
                    self.assertIn(tabs[tab][0],str(win))
                win = Screen(h,w)
                neon.draw(win,lang,"test",tabs,0,profiles,cache,8,{}, {},curses)
                self.assertIn("Node 8", str(win))
                self.assertIn("91%", str(win))
                self.assertIn("ONLINE", str(win))

    def test_themes(self):
        self.assertEqual(config.DEFAULT["theme"], "hi-tech")
        with patch("builtins.input",side_effect=["1","5"]), patch("builtins.print"), patch("termuxlop.__main__.save"):
            retro = choose_theme(config.DEFAULT)
            self.assertEqual(retro["theme"], "ice-blue")
            self.assertEqual(choose_theme(retro), config.DEFAULT)
        with patch.dict("os.environ",{"NO_COLOR":"1"}):
            self.assertIn("01010100",banner.render(retro["theme"],80))
            for w in range(1,130):
                self.assertTrue(all(len(line)<=w for line in banner.render("hi-tech",w).splitlines()))

    def test_graphs_and_alerts(self):
        profiles = [dict(name=f"Node {i}",host="example.org",user="test",port=22,key="") for i in range(4)]
        ids = list(map(monitor.identity,profiles))
        cache = {ids[0]:dict(state="ONLINE",cpu_pct=80),ids[1]:dict(state="TIMEOUT"),
                 ids[2]:dict(state="ONLINE",disk_pct=90)}
        self.assertEqual([i for _,i,_ in neon.alerts(profiles,cache)], [2,1,0])
        state = dict(graphs=True, history={ids[0]:[dict(cpu_pct=v,memory_pct=v,disk_pct=v) for v in (0,50,100)]})
        win = Screen(14,27)
        neon.draw(win,"cs","demo",control.tabs("cs"),0,profiles,cache,0,state,{},curses)
        self.assertEqual(str(win).count("▁▄█"),3)
        self.assertIn("CPU 80%",str(win))
        cache[ids[0]]["cpu_pct"]=79
        self.assertEqual(len(neon.alerts(profiles,cache)),2)

    def test_intro_skip(self):
        from unittest.mock import Mock
        win = Mock()
        win.getmaxyx.return_value = (14,27)
        win.getch.return_value = ord("t")
        with patch.dict("os.environ",{"TERMUXLOP_ANIMATION":"1"}), patch.object(curses,"ungetch") as push:
            neon.startup(win,{},curses)
            push.assert_called_once_with(ord("t"))
            win.timeout.assert_called_with(-1)

    def test_ai_shortcuts(self):
        from termuxlop import ai_menu
        for h in range(14,32):
            groups = control.tabs("cs")
            groups[3] = ("AI",ai_menu.center_options("cs"))
            win = Screen(h,60)
            neon.draw(win,"cs","demo",groups,3,[],{},6,{"engine":False},{},curses)
            self.assertIn("Paměť a Git",str(win))
            self.assertIn("Rychlý chat",str(win))
        with patch.object(ai_menu.ai_local_menu,"menu") as menu:
            ai_menu.launch("6","cs","hi-tech",{}, {})
            menu.assert_called_once_with("cs","hi-tech",{}, {},quick=True)

    def test_brand(self):
        for width in range(1,151):
            for height in (1,4,7):
                rows = banner.wordmark(width,height)
                self.assertLessEqual(len(rows),height)
                for row in rows:
                    self.assertLessEqual(sum(len(s) for s,_ in row),width)
            if width>=9:
                self.assertIn("TermuXlop",banner.render("hi-tech",width))
        for width in (38,55,80,100):
            win = Screen(26,width)
            neon.draw(win,"cs","demo",control.tabs("cs"),0,[],{},0,{}, {},curses)
            self.assertIn("TermuXlop",str(win))
            self.assertIn("Správce SSH",str(win))
