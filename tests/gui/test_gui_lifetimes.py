"""Object identity regressions independent of native allocator heuristics."""

import subprocess
import sys
from pathlib import Path

import pytest


def native(code: str, root: Path) -> None:
    """Give the event loop its own interpreter and real shutdown sequence."""
    pytest.importorskip("PySide6")
    subprocess.run([sys.executable, "-c", code, str(root)], check=True, timeout=90)


def test_business_lifetimes(tmp_path: Path) -> None:
    """Watch one live table and chart through route, query and generation changes."""
    native(
        """
import sys,weakref
from pathlib import Path
from PySide6.QtCore import QEventLoop,QTimer,QObject
from PySide6.QtQuick import QQuickWindow
from datarefine.gui import application as gui
gui.QtWebEngineQuick.initialize()
app=gui.QGuiApplication([])
engine=gui.create_window(gui.PROJECT_ROOT)
w=engine.rootObjects()[0]
assert isinstance(w,QQuickWindow)
w.setProperty("reduced",True)
v=w.findChild(QObject,"businessPage")
provider=engine.analytics
arrivals=[]
provider.result.connect(lambda data,problem:arrivals.append(problem))

def until(condition):
    loop=QEventLoop()
    timer=QTimer()
    timer.timeout.connect(lambda:loop.quit() if condition() else None)
    timer.start(25)
    guard=QTimer()
    guard.setSingleShot(True)
    guard.timeout.connect(loop.quit)
    guard.start(14000)
    loop.exec()
    assert condition()

def find(obj,name):
    if obj.objectName()==name:
        return obj
    for child in obj.childItems():
        hit=find(child,name)
        if hit is not None:
            return hit

def rendered():
    chart=w.findChild(QObject,"businessPlot")
    return chart is not None and chart.property("title")=="Profile "+str(v.property("serial"))

w.setProperty("page",5)
until(rendered)
row=find(v,"aggregateRow0")
plot=w.findChild(QObject,"businessPlot")
assert row is not None and plot is not None
destroyed=[]
row.destroyed.connect(lambda:destroyed.append(True))
for route in [6,7,8,5]*3:
    w.setProperty("page",route)
    until(rendered)
    assert w.findChild(QObject,"businessPlot") is plot
    assert find(v,"aggregateRow0") is row and row.isVisible()
    assert provider.selection
assert len(provider._defaults)==4 and not destroyed
default=provider.view(0,0,0,10,"",0,False,0)
assert default is provider.view(0,0,0,10,"",0,False,0)
v.setProperty("query","absent-result")
v.applyView(False)
assert not row.isVisible() and not provider.selection
v.change(0)
assert row.isVisible()
assert arrivals==[""]
for i in range(3):
    old=weakref.ref(provider.current)
    before=provider.token
    v.refresh()
    provider.refresh()
    assert provider.token==before+1
    provider.publish(before,None,"superseded")
    until(lambda:not provider.busy and rendered())
    assert arrivals==[""]*(i+2)
    assert provider.pool.waitForDone(3000)
    assert old() is None and len(provider._defaults)==1
    assert provider.view(0,0,0,10,"",0,False,0) is not default
    assert find(v,"aggregateRow0") is row
provider.root=Path(sys.argv[1])
previous=provider.current
v.refresh()
until(lambda:not provider.busy)
assert arrivals[-1] and provider.current is previous
v.applyView(False)
assert not provider.selection and not destroyed
QTimer.singleShot(10,w.close)
app.exec()
assert not w.isVisible() and not provider.pool.activeThreadCount()
del row,plot,provider,v,w,engine
""",
        tmp_path,
    )


def test_latest_explorer_order(tmp_path: Path) -> None:
    """Release a second worker first without sleeps or any database access."""
    native(
        """
import sys,threading
from pathlib import Path
from PySide6.QtCore import QObject,QTimer
from PySide6.QtGui import QGuiApplication
from datarefine.gui import explorer
from datarefine.gui.explore import Page
app=QGuiApplication([])
owner=QObject()
reader=explorer.Explorer(owner,Path(sys.argv[1]))
started=threading.Event()
release=threading.Event()
published=[]
received=[]
def fake(root,req,prior,step):
    if not req.filters:
        started.set()
        if not release.wait(5):raise TimeoutError
        raise ValueError("stale")
    return Page(req,"valid",1,0,1,[])
explorer.fetch=fake
def publish(data):
    published.append(data)
    release.set()
def retired(token,*unused):
    received.append(token)
    if len(received)==2:QTimer.singleShot(0,app.quit)
reader.result.connect(publish)
reader.arrived.connect(retired)
reader.query({"filters":{}},0)
assert started.wait(3)
for n in range(10):
    reader.invalidate()
reader.query({"filters":{"stock":"x"}},0)
latest=reader.version
QTimer.singleShot(8000,app.quit)
app.exec()
assert received==[latest,1]
assert len(published)==1 and not published[0]["error"]
assert not reader.pool.activeThreadCount() and not reader.writer.activeThreadCount()
""",
        tmp_path,
    )
