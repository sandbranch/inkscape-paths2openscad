#!/usr/bin/env python3
#
# paths2openscad.py
#
# This is an Inkscape extension to output paths to extruded OpenSCAD polygons
# The Inkscape objects must first be converted to paths (Path > Object to
# Path). Some paths may not work well -- the paths have to be polygons.  As
# such, paths derived from text may meet with mixed results.

# Written by Daniel C. Newman ( dan dot newman at mtbaldy dot us )
#
# 2020-06-18
#   Updated by Sillyfrog (https://github.com/sillyfrog) to support
#   Inkscape v1.0 (exclusively, prior versions) are no longer supported).
#   Updated to run under python3 now python2 is end of life.
#
# 10 June 2012
#
# 15 June 2012
#   Updated by Dan Newman to handle a single level of polygon nesting.
#   This is sufficient to handle most fonts.
#   If you want to nest two polygons, combine them into a single path
#   within Inkscape with "Path > Combine Path".
#
# 15 August 2014
#   Updated by Josef Skladanka to automatically set extruded heights
#
# 2017-03-11, juergen@fabmail.org
#   0.12 parse svg width="400mm" correctly. Came out downscaled by 3...
#
# 2017-04-08, juergen@fabmail.org
#   0.13 allow letter 'a' prefix on zsize values for anti-matter.
#        All anti-matter objects are subtracted from all normal objects.
#        raise: Offset along Z axis, to make cut-outs and balconies.
#        Refactored object_merge_extrusion_values() from convertPath().
#        Inheriting extrusion values from enclosing groups.
#
# 2017-04-10, juergen@fabmail.org
#   0.14 Started merging V7 outline mode by Neon22.
#        (http://www.thingiverse.com/thing:1065500)
#        Toplevel object from http://www.thingiverse.com/thing:1286041
#        is already included.
#
# 2017-04-16, juergen@fabmail.org
#   0.15 Fixed https://github.com/fablabnbg/inkscape-paths2openscad/
#        issues/1#issuecomment-294257592
#        Line width of V7 code became a minimum line width,
#        rendering is now based on stroke-width
#        Refactored LengthWithUnit() from getLength()
#        Finished merge with v7 code.
#        Subpath in subpath are now handled very nicely.
#        Added msg_extrude_by_hull_and_paths() outline mode with nested paths.
#
# 2017-06-12, juergen@fabmail.org
#   0.16 Feature added: scale: XXX to taper the object while extruding.

# 2017-06-15, juergen@fabmail.org
#   0.17 scale is now centered on each path. and supports an optional second
#        value for explicit Y scaling. Renamed the autoheight command line
#        option to 'parsedesc' with default true. Renamed dict auto to
#        extrusion. Rephrased all prose to refer to extrusion syntax rather
#        than auto zsize.
# 2017-06-18, juergen@fabmail.org
#   0.18 pep8 relaxed. all hard 80 cols line breaks removed.
#   Refactored the commands into a separate tab in the inx.
#   Added 'View in OpenSCAD' feature with pidfile for single instance.
#
# 2017-08-10, juergen@fabmail.org
#   0.19 fix style="" elements.
#
# 2017-11-14, juergen@fabmail.org
#   0.20 do not traverse into objects with style="display:none"
#       some precondition checks had 'pass' but should have 'continue'.
#
# 2018-01-21, juergen@fabmail.org
#   0.21 start a new openscad instance if the command has changed.
#
# 2018-01-27, juergen@fabmail.org
#   0.22 command comparison fixed. do not use 0.21 !
#
# 2018-02-18, juergen@fabmail.org
#   0.23 fixed rect with x=0 not rendered.
#        FIXME: should really use inksvg.py here too!
#
# 2018.09-09, juergen@fabmail.org
#   0.24 merged module feature, renamed Height,Raise to Zsize,Zoffset
#
# 2019-01-18, juergen@fabmail.org
#   0.25 Allow Depth,Offset instead of Zsize,Zoffset
#   Simplify the syntax description page.
#   Added parameter line_width_scale.
#   Added parameter chamfer, and module chamfer_sphere for doing minkowski
#
# 2020-03-12, juergen@fabmail.org
#   0.26 DEB: relax dependency on 'openscad' to 'openscad | bash'
#
# 2020-04-05, juergen@fabmail.org
#   0.27 Make pep8 happy again. Give proper error message, when file was not saved.
#
# CAUTION: keep the version number in sync with paths2openscad.inx about page

# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA

import os
import sys
import os.path
import inkex
import inkex.localization
import inkex.paths
import inkex.bezier
from inkex.transforms import Transform
import math
import re
import time
import tempfile
import gettext
import unicodedata
import shlex

VERSION = "0.27"  # CAUTION: Keep in sync with all *.inx files
DEFAULT_WIDTH = 100
DEFAULT_HEIGHT = 100
# Parse all these as 56.7 mm zsize:
#  "path1234_56_7_mm", "pat1234____57.7mm", "path1234_57.7__mm"
#
# The verbs Height and Raise are deprecated. Use Zsize and Zoffset, (or Depth and Offset) instead.
RE_AUTO_ZSIZE_ID = re.compile(r".*?_+([aA]?\d+(?:[_\.]\d+)?)_*mm$")
RE_AUTO_ZSIZE_DESC = re.compile(
    r"^(?:[Hh]eight|[Dd]epth|[Zz]-?size):\s*([aA]?\d+(?:\.\d+)?) ?mm$", re.MULTILINE
)
RE_AUTO_SCALE_DESC = re.compile(
    r"^(?:sc|[Ss]cale|[Tt]aper):\s*(\d+(?:\.\d+)?(?: ?, ?\d+(?:\.\d+)?)?) ?%$",
    re.MULTILINE,
)
RE_AUTO_ZOFFSET_DESC = re.compile(
    r"^(?:[Rr]aise|[Zz]-?offset|[Oo]ffset):\s*(\d+(?:\.\d+)?) ?mm$", re.MULTILINE
)
DESC_TAGS = ["desc", inkex.addNS("desc", "svg")]

# CAUTION: keep these defaults in sync with paths2openscad.inx
# Double quotes work in the Windows shell too, and with an apostrophe in
# the file name; binary STL (OpenSCAD 2021.01 and later) is about half the
# size. Both from MightyScape's copy by Mario Voigt.
INX_SCADVIEW = os.getenv("INX_SCADVIEW", 'openscad "{NAME}.scad"')
INX_SCAD2STL = os.getenv("INX_SCAD2STL", 'openscad "{NAME}.scad" --export-format binstl -o "{NAME}.stl"')
INX_STL_POSTPROCESSING = os.getenv("INX_STL_POSTPROCESSING", 'cura "{NAME}.stl" &')


def IsProcessRunning(pid):
    """
    Windows code from https://stackoverflow.com/questions/7647167/check-if-a-process-is-running-in-python-in-linux-unix
    """
    sys_platform = sys.platform.lower()
    if sys_platform.startswith("win"):
        import subprocess

        ps = subprocess.Popen(
            r'tasklist.exe /NH /FI "PID eq %d"' % (pid),
            shell=True,
            stdout=subprocess.PIPE,
        )
        output = ps.stdout.read().decode("utf-8", "replace")
        ps.stdout.close()
        ps.wait()
        if str(pid) in output:
            return True
        return False
    else:
        # OSX sys_platform.startswith('darwin'):
        # and Linux
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False


# Shell words: quoted strings and runs of other non-blank characters.
SHELL_WORD = re.compile(r"""(?:"[^"]*"|'[^']*'|[^\s"'])+""")
PLACEHOLDER = re.compile(r"\{(NAME|SCAD|STL)\}")
# Characters that need a shell: pipes, redirection, variables, globs...
SHELL_SYNTAX = re.compile(r"[|&;<>()$`\\*?\[\]~!#]")


def isWindows():
    return sys.platform.lower().startswith("win")


def quoteArg(value, windows=None):
    """value quoted as one argument for the platform's shell."""
    if windows is None:
        windows = isWindows()
    if windows:
        # cmd.exe has no escape for " inside double quotes, and expands
        # %VAR% even there.
        if '"' in value or "%" in value:
            raise ValueError(
                'The file name {} contains " or %, which cannot be passed '
                "safely to a command on Windows.".format(value)
            )
        return '"%s"' % value
    return shlex.quote(value)


def fillCommand(template, names, windows=None):
    """
    Fill the placeholders ({NAME}, {SCAD}, {STL}) of a command template.

    Each shell word holding a placeholder becomes its value quoted for
    the platform. Quotes the template put in that word are dropped first
    (old templates used '{NAME}.scad', new ones "{NAME}.scad"), so a file
    name with an apostrophe, a space, $ or a backtick stays one literal
    argument. A trailing '&' means: run in the background.

    Returns (command, use_shell, background). use_shell is False when the
    template is a plain program with arguments (no pipes, redirection,
    variables, ...); such a command then runs without any shell (except
    on Windows, where it always goes through the shell as before).
    """
    if windows is None:
        windows = isWindows()
    cmd = template.strip()
    background = cmd.endswith("&") and not cmd.endswith("&&")
    if background:
        cmd = cmd[:-1].rstrip()
    plain = [True]

    def word(m):
        w = m.group(0)
        if PLACEHOLDER.search(w):
            bare = w.replace('"', "").replace("'", "")
            value = PLACEHOLDER.sub(lambda p: names.get(p.group(1), p.group(0)), bare)
            return quoteArg(value, windows)
        # text in single quotes is literal; anywhere else ($, backticks
        # even in double quotes) it may need the shell
        if SHELL_SYNTAX.search(re.sub(r"'[^']*'", "", w)):
            plain[0] = False
        return w

    cmd = SHELL_WORD.sub(word, cmd)
    return cmd, windows or not plain[0], background


def runCommand(cmd, use_shell, background=False):
    """
    Run cmd as made by fillCommand.

    In the background it is detached: no pipes (output to /dev/null), its
    own session, and not waited for. So the extension returns at once and
    the program does not hold Inkscape's output pipe open (a slicer
    started with '&' used to keep Inkscape waiting until it was closed).
    Returns the Popen object.

    In the foreground the output goes to temporary files rather than
    pipes, so a program the command starts in the background cannot keep
    us waiting either. Returns (proc, stdout, stderr), output as bytes.
    """
    import subprocess

    args = cmd if use_shell else shlex.split(cmd)
    if background:
        kw = {}
        if isWindows():
            kw["creationflags"] = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        else:
            kw["start_new_session"] = True
        try:
            return subprocess.Popen(
                args,
                shell=use_shell,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **kw
            )
        except OSError as e:
            raise OSError("%s failed: errno=%s %s" % (cmd, e.errno, e.strerror))
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            proc = subprocess.Popen(
                args, shell=use_shell, stdin=subprocess.DEVNULL, stdout=out, stderr=err
            )
        except OSError as e:
            return None, b"", ("%s failed: errno=%s %s" % (cmd, e.errno, e.strerror)).encode()
        proc.wait()
        out.seek(0)
        err.seek(0)
        return proc, out.read(), err.read()


def pointInBBox(pt, bbox):
    """
    Determine if the point pt=[x, y] lies on or within the bounding
    box bbox=[xmin, xmax, ymin, ymax].
    """

    # if ( x < xmin ) or ( x > xmax ) or ( y < ymin ) or ( y > ymax )
    if (pt[0] < bbox[0]) or (pt[0] > bbox[1]) or (pt[1] < bbox[2]) or (pt[1] > bbox[3]):
        return False
    else:
        return True


def bboxInBBox(bbox1, bbox2):
    """
    Determine if the bounding box bbox1 lies on or within the
    bounding box bbox2.  NOTE: we do not test for strict enclosure.

    Structure of the bounding boxes is

    bbox1 = [ xmin1, xmax1, ymin1, ymax1 ]
    bbox2 = [ xmin2, xmax2, ymin2, ymax2 ]
    """

    # if ( xmin1 < xmin2 ) or ( xmax1 > xmax2 ) or
    # ( ymin1 < ymin2 ) or ( ymax1 > ymax2 )

    if (
        (bbox1[0] < bbox2[0])
        or (bbox1[1] > bbox2[1])
        or (bbox1[2] < bbox2[2])
        or (bbox1[3] > bbox2[3])
    ):
        return False
    else:
        return True


def pointInPoly(p, poly, bbox=None):
    """
    Use a ray casting algorithm to see if the point p = [x, y] lies within
    the polygon poly = [[x1,y1],[x2,y2],...].  Returns True if the point
    is within poly, lies on an edge of poly, or is a vertex of poly.
    """

    if (p is None) or (poly is None):
        return False

    # Check to see if the point lies outside the polygon's bounding box
    if bbox is not None:
        if not pointInBBox(p, bbox):
            return False

    # Check to see if the point is a vertex
    if p in poly:
        return True

    # Handle a boundary case associated with the point
    # lying on a horizontal edge of the polygon
    x = p[0]
    y = p[1]
    p1 = poly[0]
    p2 = poly[1]
    for i in range(len(poly)):
        if i != 0:
            p1 = poly[i - 1]
            p2 = poly[i]
        if (
            (y == p1[1])
            and (p1[1] == p2[1])
            and (x > min(p1[0], p2[0]))
            and (x < max(p1[0], p2[0]))
        ):
            return True

    n = len(poly)
    inside = False

    p1_x, p1_y = poly[0]
    for i in range(n + 1):
        p2_x, p2_y = poly[i % n]
        if y > min(p1_y, p2_y):
            if y <= max(p1_y, p2_y):
                if x <= max(p1_x, p2_x):
                    if p1_y != p2_y:
                        intersect = p1_x + (y - p1_y) * (p2_x - p1_x) / (p2_y - p1_y)
                        if x <= intersect:
                            inside = not inside
                    else:
                        inside = not inside
        p1_x, p1_y = p2_x, p2_y

    return inside


def polyInPoly(poly1, bbox1, poly2, bbox2):
    """
    Determine if polygon poly2 = [[x1,y1],[x2,y2],...]
    contains polygon poly1.

    The bounding box information, bbox=[xmin, xmax, ymin, ymax]
    is optional.  When supplied it can be used to perform rejections.
    Note that one bounding box containing another is not sufficient
    to imply that one polygon contains another.  It's necessary, but
    not sufficient.
    """

    # See if poly1's bboundin box is NOT contained by poly2's bounding box
    # if it isn't, then poly1 cannot be contained by poly2.

    if (bbox1 is not None) and (bbox2 is not None):
        if not bboxInBBox(bbox1, bbox2):
            return False

    # To see if poly1 is contained by poly2, we need to ensure that each
    # vertex of poly1 lies on or within poly2

    for p in poly1:
        if not pointInPoly(p, poly2, bbox2):
            return False

    # Looks like poly1 is contained on or in Poly2

    return True


def scadIdentifier(name):
    """
    name as an OpenSCAD identifier. OpenSCAD only takes ASCII letters,
    digits and underscores (a module named after "Tür.svg" is a syntax
    error), so umlauts become ae, oe, ue (as in MightyScape's copy by Mario
    Voigt), other accented letters lose their accents and everything else
    becomes an underscore.
    """
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("Ä", "Ae"), ("Ö", "Oe"), ("Ü", "Ue"), ("ß", "ss")):
        name = name.replace(a, b)
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    name = re.sub("[^A-Za-z0-9_]", "_", name)
    return name or "inkscape"


def decoded(output):
    """Command output (bytes from a pipe) as text for a message."""
    if isinstance(output, bytes):
        return output.decode("utf-8", "replace")
    return output


def signedArea(poly):
    """Twice the signed area of polygon poly = [[x1,y1],[x2,y2],...]."""
    a = 0.0
    n = len(poly)
    for k in range(n):
        x1, y1 = poly[k - 1][0], poly[k - 1][1]
        x2, y2 = poly[k][0], poly[k][1]
        a += x1 * y2 - x2 * y1
    return a


def dropNonzeroInnerSubpaths(path):
    """
    With fill-rule:nonzero a subpath inside another one is only a hole when
    the winding number changes between zero and non-zero across it (fonts
    wind holes the other way). Drop nested subpaths that do not change
    whether the area is filled, so the even-odd nesting used for the
    OpenSCAD polygon gives the same result as nonzero.

    path is a list of [vertices, bbox] as built by getPathVertices().
    """
    n = len(path)
    if n < 2:
        return path
    dirs = []
    for sub, bbox in path:
        a = signedArea(sub)
        dirs.append(0 if a == 0 else (1 if a > 0 else -1))
    keep = []
    for j in range(n):
        outside = 0
        for i in range(n):
            if i != j and polyInPoly(path[j][0], path[j][1], path[i][0], path[i][1]):
                outside += dirs[i]
        if (outside != 0) != (outside + dirs[j] != 0):
            keep.append(path[j])
    return keep


def subdivideCubicPath(sp, flat, i=1):
    """
    [ Lifted from eggbot.py with impunity ]

    Break up a bezier curve into smaller curves, each of which
    is approximately a straight line within a given tolerance
    (the "smoothness" defined by [flat]).

    This is a modified version of cspsubdiv.cspsubdiv(): rewritten
    because recursion-depth errors on complicated line segments
    could occur with cspsubdiv.cspsubdiv().
    """

    while True:
        while True:
            if i >= len(sp):
                return

            p0 = sp[i - 1][1]
            p1 = sp[i - 1][2]
            p2 = sp[i][0]
            p3 = sp[i][1]

            b = (p0, p1, p2, p3)

            if inkex.bezier.maxdist(b) > flat:
                break

            i += 1

        one, two = inkex.bezier.beziersplitatt(b, 0.5)
        sp[i - 1][2] = one[1]
        sp[i][0] = two[2]
        p = [one[2], one[3], two[1]]
        sp[i:1] = [p]


def msg_linear_extrude(id, prefix):
    msg = (
        "    translate (%s_%d_center) linear_extrude(height=h, convexity=10, scale=0.01*s)\n"
        + "      translate (-%s_%d_center) polygon(%s_%d_points);\n"
    )
    return msg % (id, prefix, id, prefix, id, prefix)


def msg_linear_extrude_by_paths(id, prefix):
    msg = (
        "    translate (%s_%d_center) linear_extrude(height=h, convexity=10, scale=0.01*s)\n"
        + "      translate (-%s_%d_center) polygon(%s_%d_points, %s_%d_paths);\n"
    )
    return msg % (id, prefix, id, prefix, id, prefix, id, prefix)


def msg_extrude_by_hull(id, prefix):
    msg = (
        "    for (t = [0: len(%s_%d_points)-2]) {\n" % (id, prefix)
        + "      hull() {\n"
        + "        translate(%s_%d_points[t]) \n" % (id, prefix)
        + "          cylinder(h=h, r=w/2, $fn=res);\n"
        + "        translate(%s_%d_points[t + 1]) \n" % (id, prefix)
        + "          cylinder(h=h, r=w/2, $fn=res);\n"
        + "      }\n"
        + "    }\n"
    )
    return msg


def msg_extrude_by_hull_and_paths(id, prefix):
    msg = (
        "    for (p = [0: len(%s_%d_paths)-1]) {\n" % (id, prefix)
        + "      pp = %s_%d_paths[p];\n" % (id, prefix)
        + "      for (t = [0: len(pp)-2]) {\n"
        + "        hull() {\n"
        + "          translate(%s_%d_points[pp[t]])\n" % (id, prefix)
        + "            cylinder(h=h, r=w/2, $fn=res);\n"
        + "          translate(%s_%d_points[pp[t+1]])\n" % (id, prefix)
        + "            cylinder(h=h, r=w/2, $fn=res);\n"
        + "        }\n"
        + "      }\n"
        + "    }\n"
    )
    return msg


class OpenSCAD(inkex.Effect):
    def __init__(self):

        inkex.localization.localize()  # does not help for localizing my *.inx file
        inkex.Effect.__init__(self)

        self.arg_parser.add_argument(
            "--tab",  # NOTE: value is not used.
            action="store",
            dest="tab",
            default="splash",
            help="The active tab when Apply was pressed",
        )

        self.arg_parser.add_argument(
            "--smoothness",
            dest="smoothness",
            type=float,
            default=float(0.2),
            action="store",
            help="Curve smoothing (less for more)",
        )

        self.arg_parser.add_argument(
            "--chamfer",
            dest="chamfer",
            type=float,
            default=float(0.),
            action="store",
            help="Add a chamfer radius, displacing all object walls outwards [mm]",
        )

        self.arg_parser.add_argument(
            "--chamfer_fn",
            dest="chamfer_fn",
            type=int,
            default=int(4),
            action="store",
            help="Chamfer precision ($fn when generating the minkowski sphere)",
        )

        self.arg_parser.add_argument(
            "--depth",
            "--zsize",
            dest="zsize",
            default="5",
            action="store",
            help="Depth (Z-size) [mm]",
        )

        self.arg_parser.add_argument(
            "--min_line_width",
            dest="min_line_width",
            type=float,
            default=float(1),
            action="store",
            help="Line width for non closed curves [mm]",
        )

        self.arg_parser.add_argument(
            "--line_width_scale_perc",
            dest="line_width_scale_perc",
            type=float,
            default=float(100),
            action="store",
            help="Percentage of SVG line width. Use e.g. 26.46 to compensate a px/mm confusion. Default: 100 [%%]",
        )

        self.arg_parser.add_argument(
            "-n",
            "--line_fn",
            dest="line_fn",
            type=int,
            default=int(4),
            action="store",
            help="Line width precision ($fn when constructing hull)",
        )

        self.arg_parser.add_argument(
            "--force_line",
            action="store",
            type=inkex.utils.Boolean,
            dest="force_line",
            default=False,
            help="Force outline mode.",
        )

        self.arg_parser.add_argument(
            "--fname",
            dest="fname",
            default="{NAME}.scad",
            action="store",
            help="openSCAD output file derived from the svg file name.",
        )

        self.arg_parser.add_argument(
            "--parsedesc",
            dest="parsedesc",
            default="true",
            action="store",
            help="Parse zsize and other parameters from object descriptions",
        )

        self.arg_parser.add_argument(
            "--scadview",
            dest="scadview",
            default="false",
            action="store",
            help="Open the file with openscad ( details see --scadviewcmd option )",
        )
        self.arg_parser.add_argument(
            "--scadviewcmd",
            dest="scadviewcmd",
            default=INX_SCADVIEW,
            action="store",
            help="Command used start an openscad viewer. Use {SCAD} for the openSCAD input.",
        )

        self.arg_parser.add_argument(
            "--scad2stl",
            dest="scad2stl",
            default="false",
            action="store",
            help="Also convert to STL ( details see --scad2stlcmd option )",
        )
        self.arg_parser.add_argument(
            "--scad2stlcmd",
            dest="scad2stlcmd",
            default=INX_SCAD2STL,
            action="store",
            help="Command used to convert to STL. You can use {NAME}.scad for the openSCAD file to read and "
            + "{NAME}.stl for the STL file to write.",
        )

        self.arg_parser.add_argument(
            "--stlpost",
            dest="stlpost",
            default="false",
            action="store",
            help="Start e.g. a slicer. This implies the --scad2stl option. ( see --stlpostcmd )",
        )
        self.arg_parser.add_argument(
            "--stlpostcmd",
            dest="stlpostcmd",
            default=INX_STL_POSTPROCESSING,
            action="store",
            help="Command used for post processing an STL file (typically a slicer). You can use {NAME}.stl for the STL file.",
        )

        self.arg_parser.add_argument(
            "--stlmodule",
            dest="stlmodule",
            default="false",
            action="store",
            help="Output configured to comment out final rendering line, to create a module file for import.",
        )

        self.userunitsx = 1.0  # Move to pure userunits per mm for v1.0
        self.userunitsy = 1.0
        self.cx = float(DEFAULT_WIDTH) / 2.0
        self.cy = float(DEFAULT_HEIGHT) / 2.0
        self.xmin, self.xmax = (1.0E70, -1.0E70)
        self.ymin, self.ymax = (1.0E70, -1.0E70)

        # List of (SVG node, subpaths, stroke scale) we will output.
        self.paths = []
        self.used_ids = set()

        # Output file handling
        self.call_list = []
        self.call_list_neg = []  # anti-matter (holes via difference)
        self.pathid = int(0)

        # Output file
        self.f = None

        # For handling an SVG viewbox attribute, we will need to know the
        # values of the document's <svg> width and height attributes as well
        # as establishing a transform from the viewbox to the display.

        self.docWidth = float(DEFAULT_WIDTH)
        self.docHeight = float(DEFAULT_HEIGHT)
        self.docTransform = Transform(None)

        # Dictionary of warnings issued.  This to prevent from warning
        # multiple times about the same problem
        self.warnings = {}

    def getDocProps(self):
        """
        Find the document name (used for {NAME} in the output file name) and
        the folder the document lives in (relative output file names are
        resolved against it).
        """
        self.inkscape_version = self.document.getroot().get(
            "{http://www.inkscape.org/namespaces/inkscape}version"
        )
        # Inkscape 1.1 and later tell extensions where the document is saved
        # (empty when it was never saved). The input file inkex gets is only
        # a temporary copy.
        docpath = self.document_path()
        if docpath:
            self.basename = os.path.splitext(os.path.basename(docpath))[0]
            self.docdir = os.path.dirname(os.path.abspath(docpath))
        else:
            sodipodi_docname = self.document.getroot().get(
                "{http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd}docname"
            )
            if sodipodi_docname is None:
                # the document was not saved.
                sodipodi_docname = "inkscape"
            self.basename = re.sub(r"\.SVG$", "", sodipodi_docname, flags=re.I)
            # The working directory of an extension is the extension
            # folder, never write there (upstream issue #24).
            self.docdir = os.environ.get("PWD") or os.path.expanduser("~")

    def handleViewBox(self):
        """
        Set up the document-wide transform from user units to millimeters.
        inkex knows about width, height and viewBox (and their units), so
        mm, px and scaled documents all come out at their real size.
        """
        self.getDocProps()
        uu_per_mm = self.svg.viewport_to_unit("1mm")
        if not uu_per_mm:
            uu_per_mm = self.svg.to_dimensionless("1mm")
        self.userunitsx = 1.0 / uu_per_mm
        self.userunitsy = self.userunitsx
        self.docTransform = Transform(scale=(self.userunitsx, self.userunitsy))

    def getPathVertices(self, path, node=None, transform=None):
        """
        Decompose the path data from an SVG element into individual
        subpaths, each subpath consisting of absolute move to and line
        to coordinates.  Place these coordinates into a list of polygon
        vertices.
        """
        if not path:
            # Path must have been devoid of any real content
            return None

        # Get a cubic super path
        p = inkex.paths.CubicSuperPath(path)
        if (not p) or (len(p) == 0):
            # Probably never happens, but...
            return None

        if transform:
            p = p.transform(transform)

        # Now traverse the cubic super path
        subpath_list = []
        subpath_vertices = []

        sp_xmin = None
        sp_xmax = None
        sp_ymin = None
        sp_ymax = None
        for sp in p:

            # We've started a new subpath
            # See if there is a prior subpath and whether we should keep it
            if len(subpath_vertices):
                subpath_list.append(
                    [subpath_vertices, [sp_xmin, sp_xmax, sp_ymin, sp_ymax]]
                )

            subpath_vertices = []
            subdivideCubicPath(sp, float(self.options.smoothness))

            # Note the first point of the subpath
            first_point = sp[0][1]
            subpath_vertices.append(first_point)
            sp_xmin = first_point[0]
            sp_xmax = first_point[0]
            sp_ymin = first_point[1]
            sp_ymax = first_point[1]

            n = len(sp)

            # Traverse each point of the subpath
            for csp in sp[1:n]:

                # Append the vertex to our list of vertices
                pt = csp[1]
                subpath_vertices.append(pt)

                # Track the bounding box of this subpath
                if pt[0] < sp_xmin:
                    sp_xmin = pt[0]
                elif pt[0] > sp_xmax:
                    sp_xmax = pt[0]
                if pt[1] < sp_ymin:
                    sp_ymin = pt[1]
                elif pt[1] > sp_ymax:
                    sp_ymax = pt[1]

            # Track the bounding box of the overall drawing
            # This is used for centering the polygons in OpenSCAD around the
            # (x,y) origin
            if sp_xmin < self.xmin:
                self.xmin = sp_xmin
            if sp_xmax > self.xmax:
                self.xmax = sp_xmax
            if sp_ymin < self.ymin:
                self.ymin = sp_ymin
            if sp_ymax > self.ymax:
                self.ymax = sp_ymax

        # Handle the final subpath
        if len(subpath_vertices):
            subpath_list.append(
                [subpath_vertices, [sp_xmin, sp_xmax, sp_ymin, sp_ymax]]
            )

        if len(subpath_list) > 0:
            # Stroke widths scale with the square root of the determinant
            # of the transform (which includes user units to mm).
            scale = math.sqrt(abs(transform.a * transform.d - transform.b * transform.c)) if transform else 1.0
            # A list, not a dict keyed by node: a node used by several
            # clones (<use>) must be output once per use (upstream issue #9).
            self.paths.append((node, subpath_list, scale))

    def convertPath(self, node, path, stroke_scale=1.0):
        def object_merge_extrusion_values(extrusion, node):

            """ Parser for description and ID fields for extrusion parameters.
                This recurse into parents, to inherit values from enclosing
                groups.
            """
            p = node.getparent()
            if p is not None and p.tag in (inkex.addNS("g", "svg"), "g"):
                object_merge_extrusion_values(extrusion, p)

            # let the node override inherited values
            rawid = node.get("id", "")
            if rawid is not None:
                zsize = RE_AUTO_ZSIZE_ID.findall(rawid)
                if zsize:
                    extrusion["zsize"] = zsize[-1].replace("_", ".")
            # let description contents override id contents.
            for tagname in DESC_TAGS:
                desc_node = node.find("./%s" % tagname)
                if desc_node is not None and desc_node.text:
                    zsize = RE_AUTO_ZSIZE_DESC.findall(desc_node.text)
                    if zsize:
                        extrusion["zsize"] = zsize[-1]
                    zscale = RE_AUTO_SCALE_DESC.findall(desc_node.text)
                    if zscale:
                        if "," in zscale[-1]:
                            extrusion["scale"] = "[" + zscale[-1] + "]"
                        else:
                            extrusion["scale"] = zscale[-1]
                    zoffset = RE_AUTO_ZOFFSET_DESC.findall(desc_node.text)
                    if zoffset:
                        extrusion["zoffset"] = zoffset[-1]
            if extrusion["zsize"][0] in ("a", "A"):
                extrusion["neg"] = True
                extrusion["zsize"] = extrusion["zsize"][1:]
            # END object_merge_extrusion_values

        if (path is None) or (len(path) == 0):
            return

        style = node.specified_style()
        if style.get("fill-rule", "nonzero") == "nonzero":
            path = dropNonzeroInnerSubpaths(path)

        # Determine which polys contain which

        contains = [[] for i in range(len(path))]
        contained_by = [[] for i in range(len(path))]

        for i in range(0, len(path)):
            for j in range(i + 1, len(path)):
                if polyInPoly(path[j][0], path[j][1], path[i][0], path[i][1]):
                    # subpath i contains subpath j
                    contains[i].append(j)
                    # subpath j is contained in subpath i
                    contained_by[j].append(i)
                elif polyInPoly(path[i][0], path[i][1], path[j][0], path[j][1]):
                    # subpath j contains subpath i
                    contains[j].append(i)
                    # subpath i is contained in subpath j
                    contained_by[i].append(j)

        # Generate an OpenSCAD module for this path
        rawid = node.get("id", "")
        if (rawid is None) or (rawid == ""):
            id = str(self.pathid) + "x"
            rawid = id
            self.pathid += 1
        else:
            id = re.sub("[^A-Za-z0-9_]+", "", rawid)
        # OpenSCAD names cannot start with a digit; clones reuse an id.
        if not id or id[0].isdigit():
            id = "p" + id
        base_id = id
        n = 2
        while id in self.used_ids:
            id = "%s_%d" % (base_id, n)
            n += 1
        self.used_ids.add(id)

        # stroke-width is in the element's own user units (CSS units are
        # relative to them, 1px = 1 user unit); stroke_scale takes it to mm.
        stroke_width = style.get("stroke-width", "1") or "1"
        try:
            stroke_width_uu = self.svg.to_dimensionless(stroke_width)
        except Exception:
            stroke_width_uu = 1.0
        stroke_width_mm = "%g" % (stroke_width_uu * stroke_scale)
        fill_color = style.get("fill", "black")
        if fill_color is None or str(fill_color) == "none":
            filled = False
        else:
            filled = True
        stroke_color = style.get("stroke", "none")
        if filled is False and (stroke_color is None or str(stroke_color) == "none"):
            inkex.errormsg(
                "WARNING: " + rawid + " has fill:none and stroke:none, object ignored."
            )
            return

        # #### global data for msg_*() functions. ####
        # fold subpaths into a single list of points and index paths.
        prefix = 0
        for i in range(0, len(path)):
            # Skip this subpath if it is contained by another one
            if len(contained_by[i]) != 0:
                continue
            subpath = path[i][0]
            bbox = path[i][1]  # [xmin, xmax, ymin, ymax]

            #
            polycenter = (
                id
                + "_"
                + str(prefix)
                + "_center = [%f,%f]"
                % (
                    (bbox[0] + bbox[1]) * .5 - self.cx,
                    (bbox[2] + bbox[3]) * .5 - self.cy,
                )
            )
            polypoints = id + "_" + str(prefix) + "_points = ["
            # polypaths = [[0,1,2], [3,4,5]]   # this path is two triangle
            polypaths = id + "_" + str(prefix) + "_paths = [["
            if len(contains[i]) == 0:
                # This subpath does not contain any subpaths
                for point in subpath:
                    polypoints += "[%f,%f]," % (
                        (point[0] - self.cx),
                        (point[1] - self.cy),
                    )
                polypoints = polypoints[:-1]
                polypoints += "];\n"
                self.f.write(polycenter + ";\n")
                self.f.write(polypoints)
                prefix += 1
            else:
                # This subpath contains other subpaths
                # collect all points into polypoints
                # also collect the indices into polypaths
                for point in subpath:
                    polypoints += "[%f,%f]," % (
                        (point[0] - self.cx),
                        (point[1] - self.cy),
                    )
                count = len(subpath)
                for k in range(0, count):
                    polypaths += "%d," % (k)
                polypaths = polypaths[:-1] + "],\n\t\t\t\t["
                # The nested paths
                for j in contains[i]:
                    for point in path[j][0]:
                        polypoints += "[%f,%f]," % (
                            (point[0] - self.cx),
                            (point[1] - self.cy),
                        )
                    for k in range(count, count + len(path[j][0])):
                        polypaths += "%d," % k
                    count += len(path[j][0])
                    polypaths = polypaths[:-1] + "],\n\t\t\t\t["
                polypoints = polypoints[:-1]
                polypoints += "];\n"
                polypaths = polypaths[:-7] + "];\n"
                # write the polys and paths
                self.f.write(polycenter + ";\n")
                self.f.write(polypoints)
                self.f.write(polypaths)
                prefix += 1
        # #### end global data for msg_*() functions. ####

        self.f.write("module poly_" + id + "(h, w, s, res=line_fn)\n{\n")
        # Element is transformed to correct size, so scale is now just for the user to
        # tweak after the fact
        self.f.write("  scale([custom_scale_x, -custom_scale_y, 1]) union()\n  {\n")

        # And add the call to the call list
        # Z-size is set by the overall module parameter
        # unless an extrusion zsize is parsed from the description or ID.
        extrusion = {"zsize": "h", "zoffset": "0", "scale": 100.0, "neg": False}
        if self.options.parsedesc == "true":
            object_merge_extrusion_values(extrusion, node)

        call_item = "translate ([0,0,%s]) poly_%s(%s, min_line_mm(%s), %s);\n" % (
            extrusion["zoffset"],
            id,
            extrusion["zsize"],
            stroke_width_mm,
            extrusion["scale"],
        )

        if extrusion["neg"]:
            self.call_list_neg.append(call_item)
        else:
            self.call_list.append(call_item)

        prefix = 0
        for i in range(0, len(path)):

            # Skip this subpath if it is contained by another one
            if len(contained_by[i]) != 0:
                continue

            subpath = path[i][0]
            bbox = path[i][1]

            if filled and not self.options.force_line:

                if len(contains[i]) == 0:
                    # This subpath does not contain any subpaths
                    poly = msg_linear_extrude(id, prefix)
                else:
                    # This subpath contains other subpaths
                    poly = msg_linear_extrude_by_paths(id, prefix)

            else:  # filled == False -> outline mode

                if len(contains[i]) == 0:
                    # This subpath does not contain any subpaths
                    poly = msg_extrude_by_hull(id, prefix)
                else:
                    # This subpath contains other subpaths
                    poly = msg_extrude_by_hull_and_paths(id, prefix)

            self.f.write(poly)
            prefix += 1

        # End the module
        self.f.write("  }\n}\n")

    def recursivelyTraverseSvg(
        self, aNodeList, matCurrent=Transform(None), parent_visibility="visible"
    ):

        """
        [ This too is largely lifted from eggbot.py ]

        Recursively walk the SVG document, building polygon vertex lists
        for each graphical element we support.

        Rendered SVG elements:
            <circle>, <ellipse>, <line>, <path>, <polygon>, <polyline>, <rect>

        Supported SVG elements:
            <group>, <use>

        Ignored SVG elements:
            <defs>, <eggbot>, <metadata>, <namedview>, <pattern>,
            processing directives

        All other SVG elements trigger an error (including <text>)
        """

        for node in aNodeList:

            if not isinstance(node.tag, (str, bytes)):
                # XML comments and processing instructions. lxml uses a
                # function reference for such node tags.
                continue

            # Ignore invisible nodes
            v = node.get("visibility", parent_visibility)
            if v == "inherit":
                v = parent_visibility
            if v == "hidden" or v == "collapse":
                continue

            try:
                if node.style.get("display", "") == "none":
                    continue
            except AttributeError:
                pass

            # First apply the current matrix transform to this node's transform
            matNew = matCurrent @ Transform(node.get("transform"))

            if node.tag == inkex.addNS("g", "svg") or node.tag == "g":

                self.recursivelyTraverseSvg(node, matNew, v)

            elif node.tag == inkex.addNS("use", "svg") or node.tag == "use":

                # A <use> element refers to another SVG element via an
                # xlink:href="#blah" attribute.  We will handle the element by
                # doing an XPath search through the document, looking for the
                # element with the matching id="blah" attribute.  We then
                # recursively process that element after applying any necessary
                # (x,y) translation.
                #
                # Notes:
                #  1. We ignore the height and width attributes as they do not
                #     apply to path-like elements, and
                #  2. Even if the use element has visibility="hidden", SVG
                #     still calls for processing the referenced element.  The
                #     referenced element is hidden only if its visibility is
                #     "inherit" or "hidden".

                refid = node.get(inkex.addNS("href", "xlink")) or node.get("href")
                if not refid:
                    continue

                # [1:] to ignore leading '#' in reference
                path = '//*[@id="%s"]' % refid[1:]
                refnode = node.xpath(path)
                if refnode:
                    x = float(node.get("x", "0"))
                    y = float(node.get("y", "0"))
                    # Note: the transform has already been applied
                    if (x != 0) or (y != 0):
                        matNew2 = matNew @ Transform(translate=(x, y))
                    else:
                        matNew2 = matNew
                    v = node.get("visibility", v)
                    self.recursivelyTraverseSvg(refnode, matNew2, v)

            elif node.tag == inkex.addNS("path", "svg"):

                path_data = node.get("d")
                if path_data:
                    self.getPathVertices(path_data, node, matNew)

            elif getattr(node, "TAG", None) in ("rect", "line", "polyline", "polygon", "circle", "ellipse"):

                # Let inkex turn the shape into a path. It knows the SVG
                # defaults (a missing x or y is 0, rounded rect corners,
                # lines and shapes touching 0).
                try:
                    if node.TAG in ("circle", "ellipse"):
                        # Two half arcs from the left to the right end, so
                        # the flattened outline keeps the exact width and
                        # height of the shape.
                        rx, ry = node.rxry()
                        cx, cy = node.center
                        if rx <= 0 or ry <= 0:
                            continue
                        shape_path = inkex.paths.Path(
                            "M %r,%r A %r,%r 0 1 0 %r,%r A %r,%r 0 1 0 %r,%r Z"
                            % (cx - rx, cy, rx, ry, cx + rx, cy, rx, ry, cx - rx, cy)
                        )
                    else:
                        shape_path = node.path
                except Exception:
                    shape_path = None
                if shape_path is not None and len(shape_path) > 0:
                    self.getPathVertices(shape_path, node, matNew)

            elif node.tag == inkex.addNS("pattern", "svg") or node.tag == "pattern":
                pass

            elif node.tag == inkex.addNS("metadata", "svg") or node.tag == "metadata":
                pass

            elif node.tag == inkex.addNS("defs", "svg") or node.tag == "defs":
                pass

            elif node.tag == inkex.addNS("desc", "svg") or node.tag == "desc":
                pass

            elif (
                node.tag == inkex.addNS("namedview", "sodipodi")
                or node.tag == "namedview"
            ):
                pass

            elif node.tag == inkex.addNS("eggbot", "svg") or node.tag == "eggbot":
                pass

            elif node.tag == inkex.addNS("text", "svg") or node.tag == "text":
                texts = []
                plaintext = ""
                for tnode in node.iterfind(".//"):  # all subtree
                    if tnode is not None and tnode.text is not None:
                        texts.append(tnode.text)
                if len(texts):
                    plaintext = "', '".join(texts)
                    inkex.errormsg('Warning: text "%s"' % plaintext)
                    inkex.errormsg(
                        "Warning: unable to draw text, please convert it to a path first."
                    )

            elif node.tag == inkex.addNS("title", "svg") or node.tag == "title":
                pass

            elif node.tag == inkex.addNS("image", "svg") or node.tag == "image":
                if "image" not in self.warnings:
                    inkex.errormsg(
                        gettext.gettext(
                            "Warning: unable to draw bitmap images; please convert them to line art first.  "
                            'Consider using the "Trace bitmap..." tool of the "Path" menu.  Mac users please '
                            "note that some X11 settings may cause cut-and-paste operations to paste in bitmap copies."
                        )
                    )
                    self.warnings["image"] = 1

            elif node.tag == inkex.addNS("pattern", "svg") or node.tag == "pattern":
                pass

            elif (
                node.tag == inkex.addNS("radialGradient", "svg")
                or node.tag == "radialGradient"
            ):
                # Similar to pattern
                pass

            elif (
                node.tag == inkex.addNS("linearGradient", "svg")
                or node.tag == "linearGradient"
            ):
                # Similar in pattern
                pass

            elif node.tag == inkex.addNS("style", "svg") or node.tag == "style":
                # This is a reference to an external style sheet and not the
                # value of a style attribute to be inherited by child elements
                pass

            elif node.tag == inkex.addNS("cursor", "svg") or node.tag == "cursor":
                pass

            elif (
                node.tag == inkex.addNS("color-profile", "svg")
                or node.tag == "color-profile"
            ):
                # Gamma curves, color temp, etc. are not relevant to single
                # color output
                pass

            elif not isinstance(node.tag, (str, bytes)):
                # This is likely an XML processing instruction such as an XML
                # comment.  lxml uses a function reference for such node tags
                # and as such the node tag is likely not a printable string.
                # Further, converting it to a printable string likely won't
                # be very useful.
                pass

            else:
                inkex.errormsg(
                    "Warning: unable to draw object <%s>, please convert it to a path first."
                    % node.tag
                )
                pass

    def recursivelyGetEnclosingTransform(self, node):

        """
        Determine the cumulative transform which node inherits from
        its chain of ancestors.
        """
        node = node.getparent()
        if node is not None:
            parent_transform = self.recursivelyGetEnclosingTransform(node)
            node_transform = node.get("transform", None)
            if node_transform is None:
                return parent_transform
            else:
                tr = Transform(node_transform)
                if parent_transform is None:
                    return tr
                else:
                    return parent_transform @ tr
        else:
            return self.docTransform

    def effect(self):
        # Viewbox handling
        self.handleViewBox()

        # First traverse the document (or selected items), reducing
        # everything to line segments.  If working on a selection,
        # then determine the selection's bounding box in the process.
        # (Actually, we just need to know its extrema on the x-axis.)

        if self.options.ids:
            # Traverse the selected objects
            for id in self.options.ids:
                transform = self.recursivelyGetEnclosingTransform(self.svg.selected[id])
                self.recursivelyTraverseSvg([self.svg.selected[id]], transform)
        else:
            # Traverse the entire document building new, transformed paths
            self.recursivelyTraverseSvg(self.document.getroot(), self.docTransform)

        # Determine the center of the drawing's bounding box
        self.cx = self.xmin + (self.xmax - self.xmin) / 2.0
        self.cy = self.ymin + (self.ymax - self.ymin) / 2.0

        # Determine which polygons lie entirely within other polygons
        try:
            self.options.fname = self.options.fname.format(**{"NAME": self.basename})
            scad_fname = os.path.expanduser(self.options.fname)
            if "/" != os.sep:
                scad_fname = scad_fname.replace("/", os.sep)
            # Relative names go next to the drawing, not into the extension
            # folder (upstream issue #24). Inkscape itself turns a relative
            # name in a path parameter into one in the extension folder,
            # so such names count as relative too.
            # Compare resolved paths: the folder may be reached through a
            # symbolic link (a linked collection such as MightyScape).
            here = os.path.realpath(os.path.dirname(os.path.abspath(__file__)))
            if (os.path.isabs(scad_fname)
                    and os.path.realpath(os.path.dirname(scad_fname)) == here):
                scad_fname = os.path.basename(scad_fname)
            if not os.path.isabs(scad_fname):
                scad_fname = os.path.join(self.docdir, scad_fname)
            self.f = open(scad_fname, "w")

            self.f.write(
                "// Generated by inkscape %s + inkscape-paths2openscad %s\n"
                % (self.inkscape_version, VERSION)
            )
            self.f.write('// %s from "%s.svg"\n' % (time.ctime(), self.basename))

            # for use in options.fname basename is derived from the sodipodi_docname by
            # stripping the svg extension - or if there is no sodipodi_docname basename is 'inkscape'.
            # for use in scadviewcmd, scad2stlcmd and stlpostcmd basename is rederived from
            # options.fname by stripping an scad extension.
            self.basename = re.sub(r"\.scad", "", scad_fname, flags=re.I)

            self.f.write(
                """
// Module names are of the form poly_<inkscape-path-id>().  As a result,
// you can associate a polygon in this OpenSCAD program with the corresponding
// SVG element in the Inkscape document by looking for the XML element with
// the attribute id=\"inkscape-path-id\".

// fudge value is used to ensure that subtracted solids are a tad taller
// in the z dimension than the polygon being subtracted from.  This helps
// keep the resulting .stl file manifold.
fudge = 0.1;
"""
            )
            if self.options.chamfer < 0.001:
                self.options.chamfer = None

            self.f.write("user_unit_scale_x = %s;\n" % (self.userunitsx))
            self.f.write("user_unit_scale_y = %s;\n" % (self.userunitsy))
            self.f.write("custom_scale_x = 1;\n")
            self.f.write("custom_scale_y = 1;\n")

            # writeout users parameters
            self.f.write("zsize = %s;\n" % (self.options.zsize))
            self.f.write("line_fn = %d;\n" % (self.options.line_fn))
            if self.options.chamfer:
                self.f.write("chamfer = %s;\n" % (self.options.chamfer))
                self.f.write("chamfer_fn = %d;\n" % (self.options.chamfer_fn))
            self.f.write("min_line_width = %s;\n" % (self.options.min_line_width))
            self.f.write(
                "line_width_scale = %s;\n" % (self.options.line_width_scale_perc * 0.01)
            )
            self.f.write(
                "function min_line_mm(w) = max(min_line_width, w * line_width_scale);\n\n"
            )

            for node, path, stroke_scale in self.paths:
                self.f.write("\n")
                self.convertPath(node, path, stroke_scale)

            if self.options.chamfer:
                self.f.write(
                    """
module chamfer_sphere(rad=chamfer, res=chamfer_fn)
{
  if(res <= 4)
  {
    // octaeder: 3 sided faces = 8
    polyhedron(
      points = [ [.0, .0, rad], [.0, .0, -rad], [ rad, .0, .0], [-rad, .0, .0], [.0, rad, .0], [.0, -rad, .0] ],
      faces = [ [4, 2, 0], [3, 4, 0], [5, 3, 0], [2, 5, 0], [5, 2, 1], [3, 5, 1], [4, 3, 1], [2 , 4, 1] ]);
  }
  else
  {
    sphere(r=rad, center=true, $fn=res);
  }
}
"""
                )

            # Come up with a name for the module based on the file name.
            name = os.path.splitext(os.path.basename(self.options.fname))[0]
            name = scadIdentifier(name)

            self.f.write("\nmodule %s(h)\n{\n" % name)
            mi = ""
            if self.options.chamfer:
                mi = "  "
                self.f.write("  minkowski()\n  {\n")

            # Now output the list of modules to call
            self.f.write(
                "%s  difference()\n%s  {\n%s    union()\n%s    {\n" % (mi, mi, mi, mi)
            )
            for call in self.call_list:
                self.f.write("%s      %s" % (mi, call))
            self.f.write("%s    }\n%s    union()\n%s    {\n" % (mi, mi, mi))
            for call in self.call_list_neg:
                self.f.write("%s      %s" % (mi, call))
            self.f.write("%s    }\n%s  }\n" % (mi, mi))
            if self.options.chamfer:
                self.f.write("    chamfer_sphere();\n  }\n")

            # The module that calls all the other ones.
            if self.options.stlmodule == "true":
                self.f.write("}\n\n//%s(zsize);\n" % (name))
            else:
                self.f.write("}\n\n%s(zsize);\n" % (name))
            self.f.close()

        except IOError as e:
            inkex.errormsg("Unable to write file " + self.options.fname)
            inkex.errormsg("ERROR: " + str(e))

        if self.options.scadview == "true":
            pidfile = os.path.join(tempfile.gettempdir(), "paths2openscad.pid")
            running = False
            try:
                cmd, use_shell, _ = fillCommand(
                    self.options.scadviewcmd, {"SCAD": scad_fname, "NAME": self.basename}
                )
            except ValueError as e:
                inkex.errormsg(str(e))
                cmd = None
            try:
                with open(pidfile) as pidf:
                    m = re.match(r"(\d+)\s+(.*)", pidf.read())
                oldpid = int(m.group(1))
                oldcmd = m.group(2)
                if cmd == oldcmd:
                    # we found a pidfile and the cmd in there is still identical.
                    # If we change the filename in the inkscape extension gui, the cmd differs, and
                    # the still running openscad would not pick up our changes.
                    # If the command is identical, we check if the pid in the pidfile is alive.
                    # If so, we assume, the still running openscad will pick up the changes.
                    #
                    # WARNING: too much magic here. We cannot really test, if the last assumption holds.
                    # Comment out the next line to always start a new instance of openscad.
                    running = IsProcessRunning(oldpid)
            except Exception:
                pass
            if cmd and not running:
                # A viewer always runs in the background, detached from
                # Inkscape.
                proc = runCommand(cmd, use_shell, background=True)
                try:
                    with open(pidfile, "w") as pidf:
                        pidf.write(str(proc.pid) + "\n" + cmd + "\n")
                except Exception:
                    pass
            # BUG alert:
            # If user changes the file viewed in openscad (save with different name, re-open that name
            #     without closing openscad, again, the still running openscad does not
            #     pick up the changes. and we have no way to tell the difference if it did.

        if self.options.stlmodule == "true" and (self.options.scad2stl == "true" or self.options.stlpost == "true"):
            # The file only defines a module, so it renders nothing: no STL
            # (MightyScape skips it too)
            inkex.errormsg("Only a module was written ('Only create a module'), so there is no STL to make.")
        elif self.options.scad2stl == "true" or self.options.stlpost == "true":
            stl_fname = self.basename + ".stl"
            try:
                os.unlink(stl_fname)
            except Exception:
                pass
            try:
                cmd, use_shell, background = fillCommand(
                    self.options.scad2stlcmd,
                    {"SCAD": scad_fname, "STL": stl_fname, "NAME": self.basename},
                )
            except ValueError as e:
                inkex.errormsg(str(e))
                return
            # The conversion must finish before the STL is used.
            proc, stdout, stderr = runCommand(cmd, use_shell, background=False)

            len = -1
            try:
                len = os.path.getsize(stl_fname)
            except Exception:
                pass
            # less than one triangle (84 header bytes + 50 per triangle in
            # binary STL): nothing came out. A plain box in binary STL is
            # only 684 bytes, so the old 1000 byte limit warned on it.
            if len < 134:
                inkex.errormsg(
                    "CMD: {} WARNING: {} is very small: {} bytes.".format(
                        cmd, stl_fname, len
                    )
                )
                inkex.errormsg("= " * 24)
                inkex.errormsg("STDOUT:\n{}".format(decoded(stdout)))
                inkex.errormsg("= " * 24)
                inkex.errormsg("STDERR:\n{}".format(decoded(stderr)))
                inkex.errormsg("= " * 24)
                if len <= 0:  # something is wrong. better stop here
                    self.options.stlpost = "false"

            if self.options.stlpost == "true":
                try:
                    cmd, use_shell, background = fillCommand(
                        self.options.stlpostcmd,
                        {"STL": stl_fname, "NAME": self.basename},
                    )
                except ValueError as e:
                    inkex.errormsg(str(e))
                    return
                # A command ending in '&' (a slicer, say) runs detached:
                # Inkscape does not wait for it, and it does not hold on
                # to Inkscape's output pipe.
                if background:
                    runCommand(cmd, use_shell, background=True)
                    return
                proc, stdout, stderr = runCommand(cmd, use_shell, background=False)
                if stdout or stderr:
                    inkex.errormsg("CMD: {}".format(cmd))
                    inkex.errormsg("= " * 24)
                if stdout:
                    inkex.errormsg("STDOUT: {}".format(decoded(stdout)))
                    inkex.errormsg("= " * 24)
                if stderr:
                    inkex.errormsg("STDERR: {}".format(decoded(stderr)))
                    inkex.errormsg("= " * 24)


if __name__ == "__main__":
    e = OpenSCAD()
    e.run()
