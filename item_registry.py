#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
منظومة التأمين الفني
إدارة الحرب الإلكترونية - علم إيمان تطور
"""

import tkinter as tk
from tkinter import ttk, messagebox
import sqlite3
import json
import hashlib
import os
import sys
import platform
import subprocess
import tempfile
import shutil

# ReportLab may pass the newer ``usedforsecurity`` keyword to hashlib.md5.
# Python/OpenSSL combinations commonly found on Windows 8.1 may reject it.
# Keep PDF generation compatible by safely ignoring that optional keyword.
_original_md5 = hashlib.md5
def _compatible_md5(data=b"", *args, **kwargs):
    kwargs.pop("usedforsecurity", None)
    return _original_md5(data, *args, **kwargs)
hashlib.md5 = _compatible_md5

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import ParagraphStyle
from xml.sax.saxutils import escape
import arabic_reshaper
from bidi.algorithm import get_display

try:
    from PIL import Image, ImageTk, ImageDraw
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# ===== Constants =====
APP_TITLE = "منظومة التأمين الفني"
DB_NAME = "items_registry.db"
LOGO_PNG = "logo.png"
LOGO_ICO = "logo.ico"
WAREHOUSE_JSON = "warehouse_data.json"
PDF_FONT = "Amiri-Regular.ttf"
SIGNATURE_LINE1 = "\u0625\u0639\u062f\u0627\u062f"  # إعداد
SIGNATURE_LINE2 = "\u0631\u0627\u0626\u062f / \u0634\u0631\u064a\u0641 \u0645\u062d\u0633\u0646 \u062f\u0633\u0648\u0642\u064a"  # رائد / شريف محسن دسوقي
STATUSES = ["\u0635\u0627\u0644\u062d", "\u0639\u0627\u0637\u0644"]  # صالح, عاطل


# ===== Helper Functions =====

def _get_script_dir():
    """Get the directory where the script/exe is located"""
    if hasattr(sys, '_MEIPASS'):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def _get_program_dir():
    """Get the permanent directory containing the script or EXE.

    Important: for a PyInstaller one-file EXE, _MEIPASS is temporary and is
    deleted after the program closes. It must never be used for user data.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _get_data_dir():
    """Return a permanent, writable directory for the SQLite database."""
    if platform.system() == "Windows":
        base_dir = os.environ.get("APPDATA") or os.path.expanduser("~")
        data_dir = os.path.join(base_dir, "Item Registry System")
    else:
        data_dir = os.path.join(os.path.expanduser("~"), ".item-registry")

    os.makedirs(data_dir, exist_ok=True)
    return data_dir


def _get_desktop_dir():
    """Return the user's Desktop folder for easy PDF sharing."""
    candidates = []
    home = os.path.expanduser("~")
    if platform.system() == "Windows":
        user_profile = os.environ.get("USERPROFILE", home)
        candidates = [os.path.join(user_profile, "Desktop"),
                      os.path.join(user_profile, "OneDrive", "Desktop")]
    else:
        candidates = [os.path.join(home, "Desktop"),
                      os.path.join(home, "سطح المكتب")]
    for path in candidates:
        if os.path.isdir(path):
            return path
    path = candidates[0]
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        return tempfile.gettempdir()
    return path


def _create_signature(parent):
    """
    Create signature widget using native Tkinter labels.
    Uses a right-aligned container frame for proper RTL display.
    """
    frame = tk.Frame(parent, bg="#f5f5f5")
    frame.pack(side="bottom", fill="x", pady=5)

    # Separator line
    sep = ttk.Separator(frame, orient="horizontal")
    sep.pack(fill="x", padx=10, pady=(0, 8))

    # Right-aligned container for RTL text
    container = tk.Frame(frame, bg="#f5f5f5")
    container.pack(side="right", padx=15, pady=2)

    # Signature text - pack from right, text aligned right
    label1 = tk.Label(container,
                      text=SIGNATURE_LINE1,
                      font=("Arial", 18, "bold"),
                      bg="#f5f5f5", fg="#2c3e50",
                      justify="right")
    label1.pack()

    label2 = tk.Label(container,
                      text=SIGNATURE_LINE2,
                      font=("Arial", 16, "bold"),
                      bg="#f5f5f5", fg="#2c3e50",
                      justify="right")
    label2.pack()

    return frame


def _add_watermark(parent, width=800, height=600):
    """Add logo watermark as background canvas"""
    if not HAS_PIL:
        return None

    script_dir = _get_script_dir()
    logo_path = os.path.join(script_dir, LOGO_PNG)
    if not os.path.exists(logo_path):
        return None

    try:
        img = Image.open(logo_path)
        img = img.resize((width, height), Image.LANCZOS)
        img = img.convert("RGBA")

        # Make watermark semi-transparent (25% opacity = clearly visible)
        r, g, b, a = img.split()
        a = a.point(lambda x: int(x * 0.25))
        img = Image.merge("RGBA", (r, g, b, a))

        watermark_tk = ImageTk.PhotoImage(img)

        canvas = tk.Canvas(parent, width=width, height=height,
                           highlightthickness=0, bg="#f5f5f5")
        canvas.place(relx=0.5, rely=0.5, anchor="center")
        canvas.create_image(width // 2, height // 2,
                            image=watermark_tk, anchor="center")
        canvas._watermark = watermark_tk  # prevent garbage collection

        return canvas
    except Exception as e:
        print(f"Watermark error: {e}")
        return None


def _set_window_icon(window):
    """Set the application window icon"""
    script_dir = _get_script_dir()
    ico_path = os.path.join(script_dir, LOGO_ICO)
    if os.path.exists(ico_path):
        try:
            window.iconbitmap(ico_path)
        except:
            pass
    # Also set the raster emblem explicitly; this avoids the generic Tk icon
    # on Windows systems that cache or reject an ICO resource.
    if HAS_PIL:
        png_path = os.path.join(script_dir, LOGO_PNG)
        if os.path.exists(png_path):
            try:
                icon_image = Image.open(png_path).convert("RGBA")
                icon_image.thumbnail((32, 32), Image.LANCZOS)
                window._emblem_icon = ImageTk.PhotoImage(icon_image)
                window.iconphoto(True, window._emblem_icon)
            except Exception:
                pass


def _rtl(text):
    """Shape Arabic text for a PDF TrueType font."""
    return get_display(arabic_reshaper.reshape(str(text or "")))


def _open_pdf_preview(pdf_path):
    """Open a PDF with the Windows default viewer without blocking creation."""
    if platform.system() == "Windows":
        # Try the standard file association first.  On some Windows 8.1
        # installations, passing a PDF directly to explorer.exe can produce
        # "Invalid value for register" even though the file is valid.
        try:
            os.startfile(pdf_path)
            return True
        except Exception:
            pass
        try:
            subprocess.Popen(["rundll32.exe", "url.dll,FileProtocolHandler", pdf_path])
            return True
        except Exception:
            pass
        try:
            subprocess.Popen(["explorer.exe", "/select,", pdf_path])
            return True
        except Exception:
            return False
    if platform.system() == "Linux":
        try:
            subprocess.Popen(["xdg-open", pdf_path])
            return True
        except Exception:
            return False
    return False


def _create_pdf(lines, filename_prefix="item_report"):
    """Create an Arabic PDF and open it for preview; printing is user-controlled."""
    font_path = os.path.join(_get_script_dir(), PDF_FONT)
    font_name = "Amiri"
    if font_name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(font_name, font_path))
    pdf_path = os.path.join(_get_desktop_dir(), filename_prefix + ".pdf")
    page_w, page_h = A4
    pdf = canvas.Canvas(pdf_path, pagesize=A4)
    pdf.setFont(font_name, 16)
    y = page_h - 55
    for line in lines:
        if y < 55:
            pdf.showPage()
            pdf.setFont(font_name, 13)
            y = page_h - 55
        pdf.drawRightString(page_w - 45, y, _rtl(line))
        y -= 25
    pdf.save()
    opened = _open_pdf_preview(pdf_path)
    if opened:
        messagebox.showinfo("معاينة PDF", f"تم إنشاء ملف المعاينة وفتحه:\n{pdf_path}")
    else:
        messagebox.showwarning("تم إنشاء PDF", f"تم إنشاء الملف، لكن لا يوجد عارض PDF متاح لفتحه تلقائيًا:\n{pdf_path}")
    return pdf_path


def _print_item(item_data):
    """Create and open a PDF preview for one item."""
    _item_id, name, status, number, unit, notes = item_data
    lines = ["منظومة التأمين الفني", "إدارة الحرب الإلكترونية", "------------------------------",
             f"اسم الصنف: {name}", f"الحالة: {status}", f"الرقم: {number}",
             f"الوحدة: {unit}", f"ملاحظات: {notes or ''}", "------------------------------",
             SIGNATURE_LINE1, SIGNATURE_LINE2]
    _create_pdf(lines, "item_report")


def _print_all_items(items, report_title="منظومة التأمين الفني - جميع البيانات",
                     filename="all_items_report"):
    """Create and open a tabular PDF preview for a set of registered items."""
    sorted_items = sorted(items, key=lambda item: str(item[4] or "").strip().casefold())
    pdf_path = os.path.join(_get_desktop_dir(), filename + ".pdf")
    font_path = os.path.join(_get_script_dir(), PDF_FONT)
    if "Amiri" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("Amiri", font_path))

    def cell(value):
        text = escape(str(value or ""))
        return Paragraph(_rtl(text), ParagraphStyle(
            "ArabicCell", fontName="Amiri", fontSize=8.5,
            leading=12, alignment=2, wordWrap="CJK"))

    table_data = [[cell("ملاحظات"), cell("الوحدة"), cell("الرقم"),
                   cell("الحالة"), cell("اسم الصنف"), cell("م")]]
    if sorted_items:
        for index, item in enumerate(sorted_items, 1):
            _item_id, name, status, number, unit, notes = item
            table_data.append([cell(notes), cell(unit or "غير محدد"),
                               cell(number), cell(status), cell(name), cell(index)])
    else:
        table_data.append([cell("لا توجد أصناف مسجلة حاليًا"), "", "", "", "", ""])

    doc = SimpleDocTemplate(pdf_path, pagesize=A4, rightMargin=28,
                            leftMargin=28, topMargin=35, bottomMargin=45)
    title_style = ParagraphStyle("ArabicTitle", fontName="Amiri", fontSize=16,
                                 leading=22, alignment=2, spaceAfter=8)
    signature_style = ParagraphStyle("ArabicSignature", fontName="Amiri", fontSize=11,
                                     leading=16, alignment=2, spaceBefore=10)
    table = Table(table_data, colWidths=[145, 75, 58, 65, 155, 28], repeatRows=1)
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#555555")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d9eaf7")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f4f7f9")]),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story = [Paragraph(_rtl(report_title), title_style),
             Paragraph(_rtl("إدارة الحرب الإلكترونية"), title_style), table,
             Spacer(1, 10), Paragraph(_rtl(SIGNATURE_LINE1), signature_style),
             Paragraph(_rtl(SIGNATURE_LINE2), signature_style)]
    doc.build(story)
    if _open_pdf_preview(pdf_path):
        messagebox.showinfo("معاينة PDF", f"تم إنشاء جدول الطباعة وفتحه:\n{pdf_path}")
    else:
        messagebox.showwarning("تم إنشاء جدول PDF", f"تم إنشاء الجدول، لكن لا يوجد عارض PDF متاح لفتحه تلقائيًا:\n{pdf_path}")
    return pdf_path


def _print_warehouse_report(data):
    """Create a tabular PDF report for the warehouse register."""
    pdf_path = os.path.join(_get_desktop_dir(), "warehouse_register_report.pdf")
    font_path = os.path.join(_get_script_dir(), PDF_FONT)
    if "Amiri" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("Amiri", font_path))

    def cell(value):
        text = escape(str(value or ""))
        return Paragraph(_rtl(text), ParagraphStyle(
            "WarehouseCell", fontName="Amiri", fontSize=8,
            leading=11, alignment=2, wordWrap="CJK"))

    table_data = [[cell("ملاحظات"), cell("الكمية الموجودة"), cell("خروج"),
                   cell("دخول"), cell("الكمية الافتتاحية"), cell("اسم الصنف"),
                   cell("رقم السجل")]]
    index = 1
    for block in data.get("blocks", []):
        for row in block.get("rows", []):
            table_data.append([
                cell(row.get("notes", "")),
                cell(_warehouse_existing(row)),
                cell(row.get("exit", "")),
                cell(row.get("entry", "")),
                cell(row.get("opening", "")),
                cell(row.get("name", "")),
                cell(index),
            ])
            index += 1
    if len(table_data) == 1:
        table_data.append([cell("لا توجد بيانات في سجل المخزن"), "", "", "", "", "", ""])

    doc = SimpleDocTemplate(pdf_path, pagesize=A4, rightMargin=24,
                            leftMargin=24, topMargin=35, bottomMargin=45)
    title_style = ParagraphStyle("WarehouseTitle", fontName="Amiri", fontSize=16,
                                 leading=22, alignment=2, spaceAfter=8)
    signature_style = ParagraphStyle("WarehouseSignature", fontName="Amiri", fontSize=11,
                                     leading=16, alignment=2, spaceBefore=10)
    table = Table(table_data, colWidths=[105, 85, 48, 48, 85, 155, 42], repeatRows=1)
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#555555")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d9eaf7")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f4f7f9")]),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story = [Paragraph(_rtl("منظومة التأمين الفني - تقرير سجل المخزن"), title_style),
             Paragraph(_rtl("الكمية الموجودة = الكمية الافتتاحية + دخول - خروج"), title_style),
             table, Spacer(1, 10), Paragraph(_rtl(SIGNATURE_LINE1), signature_style),
             Paragraph(_rtl(SIGNATURE_LINE2), signature_style)]
    doc.build(story)
    if _open_pdf_preview(pdf_path):
        messagebox.showinfo("معاينة PDF", f"تم إنشاء تقرير سجل المخزن وفتحه:\n{pdf_path}")
    else:
        messagebox.showwarning("تم إنشاء التقرير", f"تم إنشاء التقرير، لكن تعذر فتحه تلقائيًا:\n{pdf_path}")
    return pdf_path


# ===== Database Manager =====

class DatabaseManager:
    """SQLite database manager for items"""

    def __init__(self):
        self.db_path = os.path.join(_get_data_dir(), DB_NAME)
        self._migrate_old_database_if_needed()
        self._init_db()

    def _migrate_old_database_if_needed(self):
        """Copy a database made by an older build into the permanent folder."""
        if os.path.exists(self.db_path):
            return

        old_db_path = os.path.join(_get_program_dir(), DB_NAME)
        if os.path.abspath(old_db_path) == os.path.abspath(self.db_path):
            return

        if os.path.exists(old_db_path):
            try:
                shutil.copy2(old_db_path, self.db_path)
            except OSError:
                # The application can still create a new database below.
                pass

    def _init_db(self):
        """Initialize database and create table if not exists"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'صالح',
                number TEXT DEFAULT '',
                unit TEXT DEFAULT '',
                notes TEXT DEFAULT ''
            )
        """)
        conn.commit()
        conn.close()

    def get_all_items(self):
        """Get all items from database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, status, number, unit, notes FROM items ORDER BY id")
        items = cursor.fetchall()
        conn.close()
        return items

    def add_item(self, name, status, number, unit, notes):
        """Add new item"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO items (name, status, number, unit, notes) VALUES (?, ?, ?, ?, ?)",
            (name, status, number, unit, notes)
        )
        conn.commit()
        conn.close()

    def update_item(self, item_id, name, status, number, unit, notes):
        """Update existing item"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE items SET name=?, status=?, number=?, unit=?, notes=? WHERE id=?",
            (name, status, number, unit, notes, item_id)
        )
        conn.commit()
        conn.close()

    def delete_item(self, item_id):
        """Delete item"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM items WHERE id=?", (item_id,))
        conn.commit()
        conn.close()

    def search_items(self, query):
        """Search items by name, number, or status"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        search_term = f"%{query}%"
        cursor.execute(
            "SELECT id, name, status, number, unit, notes FROM items "
            "WHERE name LIKE ? OR number LIKE ? OR status LIKE ? ORDER BY id",
            (search_term, search_term, search_term)
        )
        results = cursor.fetchall()
        conn.close()
        return results

    def get_item_by_id(self, item_id):
        """Get single item by ID"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, name, status, number, unit, notes FROM items WHERE id=?",
            (item_id,)
        )
        item = cursor.fetchone()
        conn.close()
        return item

    def get_count(self):
        """Get total items count"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM items")
        count = cursor.fetchone()[0]
        conn.close()
        return count


# ===== Add Item Window =====

class AddItemWindow:
    """Window to add a new item"""

    def __init__(self, parent, db, on_added=None):
        self.parent = parent
        self.db = db
        self.on_added = on_added
        self.result = None

        self.window = tk.Toplevel(parent)
        self.window.title("إضافة صنف جديد")
        self.window.geometry("550x520")
        self.window.configure(bg="#f5f5f5")
        self.window.transient(parent)
        self.window.grab_set()

        _set_window_icon(self.window)

        # Center
        self.window.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 550) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 520) // 2
        self.window.geometry(f"+{x}+{y}")

        self._create_widgets()

    def _create_widgets(self):
        # Watermark
        _add_watermark(self.window, 550, 520)

        # Title
        title = tk.Label(self.window, text="إضافة صنف جديد",
                         font=("Arial", 18, "bold"),
                         bg="#f5f5f5", fg="#2c3e50")
        title.pack(pady=15)

        # Form using grid layout - each field on its own row
        form = tk.Frame(self.window, bg="#f5f5f5")
        form.pack(pady=10, padx=40, fill="x")

        # Row 1: Name
        row1 = tk.Frame(form, bg="#f5f5f5")
        row1.pack(fill="x", pady=8)
        tk.Label(row1, text="اسم الصنف:", font=("Arial", 12),
                 bg="#f5f5f5").pack(side="right", padx=(5, 10))
        self.name_var = tk.StringVar()
        tk.Entry(row1, textvariable=self.name_var, font=("Arial", 12),
                 width=35).pack(side="left", padx=5)

        # Row 2: Status
        row2 = tk.Frame(form, bg="#f5f5f5")
        row2.pack(fill="x", pady=8)
        tk.Label(row2, text="الحالة:", font=("Arial", 12),
                 bg="#f5f5f5").pack(side="right", padx=(5, 10))
        self.status_var = tk.StringVar(value=STATUSES[0])
        ttk.Combobox(row2, textvariable=self.status_var,
                     values=STATUSES, state="readonly",
                     width=20).pack(side="left", padx=5)

        # Row 3: Number
        row3 = tk.Frame(form, bg="#f5f5f5")
        row3.pack(fill="x", pady=8)
        tk.Label(row3, text="الرقم:", font=("Arial", 12),
                 bg="#f5f5f5").pack(side="right", padx=(5, 10))
        self.number_var = tk.StringVar()
        tk.Entry(row3, textvariable=self.number_var, font=("Arial", 12),
                 width=35).pack(side="left", padx=5)

        # Row 4: Unit
        row4 = tk.Frame(form, bg="#f5f5f5")
        row4.pack(fill="x", pady=8)
        tk.Label(row4, text="الوحدة:", font=("Arial", 12),
                 bg="#f5f5f5").pack(side="right", padx=(5, 10))
        self.unit_var = tk.StringVar()
        tk.Entry(row4, textvariable=self.unit_var, font=("Arial", 12),
                 width=35).pack(side="left", padx=5)

        # Row 5: Notes
        row5 = tk.Frame(form, bg="#f5f5f5")
        row5.pack(fill="x", pady=8)
        tk.Label(row5, text="ملاحظات:", font=("Arial", 12),
                 bg="#f5f5f5").pack(side="right", padx=(5, 10))
        self.notes_var = tk.StringVar()
        tk.Entry(row5, textvariable=self.notes_var, font=("Arial", 12),
                 width=35).pack(side="left", padx=5)

        # Buttons
        btn_frame = tk.Frame(self.window, bg="#f5f5f5")
        btn_frame.pack(pady=20)

        save_btn = tk.Button(btn_frame, text="حفظ", font=("Arial", 13, "bold"),
                              bg="#27ae60", fg="white", width=12, height=2,
                              command=self._save)
        save_btn.pack(side="left", padx=10)

        cancel_btn = tk.Button(btn_frame, text="إلغاء", font=("Arial", 13, "bold"),
                                bg="#e74c3c", fg="white", width=12, height=2,
                                command=self.window.destroy)
        cancel_btn.pack(side="left", padx=10)

        # Signature
        _create_signature(self.window)

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تحذير", "يرجى إدخال اسم الصنف")
            return

        self.db.add_item(
            name,
            self.status_var.get(),
            self.number_var.get().strip(),
            self.unit_var.get().strip(),
            self.notes_var.get().strip()
        )
        self.result = "added"
        if self.on_added:
            self.on_added()
        messagebox.showinfo("نجاح", "تم إضافة الصنف بنجاح")
        self.window.destroy()


# ===== Search Window =====

class SearchWindow:
    """Window to search and manage items"""

    def __init__(self, parent, db, on_refresh=None, inactive_only=False):
        self.parent = parent
        self.db = db
        self.on_refresh = on_refresh
        self.inactive_only = inactive_only
        self.window = tk.Toplevel(parent)
        self.window.title("المعدات العاطلة" if inactive_only else "البحث عن صنف")
        self.window.geometry("780x600")
        self.window.configure(bg="#f5f5f5")
        self.window.transient(parent)
        self.window.grab_set()

        _set_window_icon(self.window)

        # Center
        self.window.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 780) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 600) // 2
        self.window.geometry(f"+{x}+{y}")

        self._create_widgets()

    def _create_widgets(self):
        # Watermark
        _add_watermark(self.window, 780, 600)

        # Title
        title = tk.Label(self.window,
                         text="المعدات العاطلة" if self.inactive_only else "البحث عن صنف",
                         font=("Arial", 18, "bold"),
                         bg="#f5f5f5", fg="#2c3e50")
        title.pack(pady=15)

        # Search bar
        search_frame = tk.Frame(self.window, bg="#f5f5f5")
        search_frame.pack(pady=10, fill="x", padx=20)

        tk.Label(search_frame, text="ابحث:", font=("Arial", 12),
                 bg="#f5f5f5").pack(side="right", padx=5)
        self.search_var = tk.StringVar()
        search_entry = tk.Entry(search_frame, textvariable=self.search_var,
                                 font=("Arial", 12), width=40)
        search_entry.pack(side="right", padx=10)
        search_entry.bind("<Return>", lambda e: self._search())

        search_btn = tk.Button(search_frame, text="بحث", font=("Arial", 12, "bold"),
                                bg="#3498db", fg="white", width=8,
                                command=self._search)
        search_btn.pack(side="right", padx=5)

        show_all_btn = tk.Button(search_frame, text="عرض المعدات العاطلة" if self.inactive_only else "عرض الكل",
                                  font=("Arial", 12, "bold"),
                                  bg="#2ecc71", fg="white", width=10,
                                  command=self._show_all)
        show_all_btn.pack(side="right", padx=5)

        # Treeview
        tree_frame = tk.Frame(self.window, bg="#f5f5f5")
        tree_frame.pack(pady=10, fill="both", expand=True, padx=20)

        style = ttk.Style()
        style.configure("Search.Treeview", font=("Arial", 11), rowheight=30)
        style.configure("Search.Treeview.Heading", font=("Arial", 12, "bold"))
        style.map("Search.Treeview",
                  background=[('selected', '#3498db')],
                  foreground=[('selected', 'white')])

        columns = ("id", "name", "status", "number", "unit", "notes")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings",
                                  style="Search.Treeview")

        self.tree.heading("id", text="المعرف")
        self.tree.heading("name", text="اسم الصنف")
        self.tree.heading("status", text="الحالة")
        self.tree.heading("number", text="الرقم")
        self.tree.heading("unit", text="الوحدة")
        self.tree.heading("notes", text="ملاحظات")

        self.tree.column("id", width=60, anchor="center")
        self.tree.column("name", width=150, anchor="center")
        self.tree.column("status", width=80, anchor="center")
        self.tree.column("number", width=100, anchor="center")
        self.tree.column("unit", width=100, anchor="center")
        self.tree.column("notes", width=180, anchor="center")

        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.tree.bind("<Double-1>", self._on_double_click)

        # Action buttons
        btn_frame = tk.Frame(self.window, bg="#f5f5f5")
        btn_frame.pack(pady=10)

        edit_btn = tk.Button(btn_frame, text="✏️ تعديل", font=("Arial", 11, "bold"),
                              bg="#f39c12", fg="white", width=12, height=2,
                              command=self._edit_selected)
        edit_btn.pack(side="left", padx=10)

        print_btn = tk.Button(btn_frame, text="🖨️ طباعة", font=("Arial", 11, "bold"),
                               bg="#2980b9", fg="white", width=12, height=2,
                               command=self._print_selected)
        print_btn.pack(side="left", padx=10)

        if self.inactive_only:
            report_btn = tk.Button(btn_frame, text="📋 تقرير العاطل", font=("Arial", 11, "bold"),
                                   bg="#8e44ad", fg="white", width=15, height=2,
                                   command=self._print_inactive_report)
            report_btn.pack(side="left", padx=10)

        delete_btn = tk.Button(btn_frame, text="🗑️ حذف", font=("Arial", 11, "bold"),
                                bg="#e74c3c", fg="white", width=12, height=2,
                                command=self._delete_selected)
        delete_btn.pack(side="left", padx=10)

        # Signature
        _create_signature(self.window)

    def _search(self):
        query = self.search_var.get().strip()
        if not query:
            self._show_all()
            return

        results = self.db.search_items(query)
        if self.inactive_only:
            results = [item for item in results if item[2] == "عاطل"]
        self._populate_tree(results)

    def _show_all(self):
        items = self.db.get_all_items()
        if self.inactive_only:
            items = [item for item in items if item[2] == "عاطل"]
        self._populate_tree(items)

    def _populate_tree(self, items):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for item in items:
            self.tree.insert("", "end", values=item)

    def _on_double_click(self, event):
        self._edit_selected()

    def _get_selected_item(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("تحذير", "يرجى اختيار صنف أولاً")
            return None
        item_values = self.tree.item(selection[0])["values"]
        return item_values

    def _edit_selected(self):
        item_values = self._get_selected_item()
        if not item_values:
            return
        item_id = item_values[0]
        EditItemWindow(self.window, self.db, item_id, self._on_item_updated)

    def _on_item_updated(self):
        """Called when an item is edited - refresh the list"""
        self._search()
        if self.on_refresh:
            self.on_refresh()

    def _print_selected(self):
        item_values = self._get_selected_item()
        if not item_values:
            return
        _print_item(item_values)

    def _print_inactive_report(self):
        items = [item for item in self.db.get_all_items() if item[2] == "عاطل"]
        try:
            _print_all_items(items, "منظومة التأمين الفني - تقرير المعدات العاطلة",
                             "inactive_items_report")
        except Exception as exc:
            messagebox.showerror("خطأ في تقرير المعدات العاطلة",
                                 f"تعذر إنشاء معاينة PDF:\n{exc}")

    def _delete_selected(self):
        item_values = self._get_selected_item()
        if not item_values:
            return
        item_id = item_values[0]
        name = item_values[1]
        if messagebox.askyesno("تأكيد", f"هل تريد حذف الصنف: {name}؟"):
            self.db.delete_item(item_id)
            self._search()
            if self.on_refresh:
                self.on_refresh()


# ===== Edit Item Window =====

class EditItemWindow:
    """Window to edit an existing item"""

    def __init__(self, parent, db, item_id, on_updated=None):
        self.parent = parent
        self.db = db
        self.item_id = item_id
        self.on_updated = on_updated

        item = self.db.get_item_by_id(item_id)
        if not item:
            messagebox.showerror("خطأ", "لم يتم العثور على الصنف")
            return

        self.window = tk.Toplevel(parent)
        self.window.title("تعديل صنف")
        self.window.geometry("550x520")
        self.window.configure(bg="#f5f5f5")
        self.window.transient(parent)
        self.window.grab_set()

        _set_window_icon(self.window)

        # Center
        self.window.update_idletasks()
        x = parent.winfo_x() + (parent.winfo_width() - 550) // 2
        y = parent.winfo_y() + (parent.winfo_height() - 520) // 2
        self.window.geometry(f"+{x}+{y}")

        self._item = item
        self._create_widgets()

    def _create_widgets(self):
        # Watermark
        _add_watermark(self.window, 550, 520)

        # Title
        title = tk.Label(self.window, text="تعديل صنف",
                         font=("Arial", 18, "bold"),
                         bg="#f5f5f5", fg="#2c3e50")
        title.pack(pady=15)

        # Form: one row per field so every value can be edited visibly.
        form = tk.Frame(self.window, bg="#f5f5f5")
        form.pack(pady=8, padx=40, fill="x")
        form.columnconfigure(0, weight=1)

        def add_row(row, label_text, variable, widget_type="entry"):
            tk.Label(form, text=label_text, font=("Arial", 12),
                     bg="#f5f5f5", anchor="e", width=12).grid(
                         row=row, column=1, padx=(5, 10), pady=7, sticky="e")
            if widget_type == "status":
                widget = ttk.Combobox(form, textvariable=variable,
                                      values=STATUSES, state="readonly",
                                      width=28)
            else:
                widget = tk.Entry(form, textvariable=variable,
                                  font=("Arial", 12), width=32)
            widget.grid(row=row, column=0, padx=5, pady=7, sticky="ew")

        self.name_var = tk.StringVar(value=self._item[1])
        add_row(0, "اسم الصنف:", self.name_var)

        self.status_var = tk.StringVar(value=self._item[2])
        add_row(1, "الحالة:", self.status_var, "status")

        self.number_var = tk.StringVar(value=self._item[3])
        add_row(2, "الرقم:", self.number_var)

        self.unit_var = tk.StringVar(value=self._item[4])
        add_row(3, "الوحدة:", self.unit_var)

        self.notes_var = tk.StringVar(value=self._item[5])
        add_row(4, "ملاحظات:", self.notes_var)

        # Buttons
        btn_frame = tk.Frame(self.window, bg="#f5f5f5")
        btn_frame.pack(pady=20)

        save_btn = tk.Button(btn_frame, text="حفظ", font=("Arial", 13, "bold"),
                              bg="#27ae60", fg="white", width=12, height=2,
                              command=self._save)
        save_btn.pack(side="left", padx=10)

        cancel_btn = tk.Button(btn_frame, text="إلغاء", font=("Arial", 13, "bold"),
                                bg="#e74c3c", fg="white", width=12, height=2,
                                command=self.window.destroy)
        cancel_btn.pack(side="left", padx=10)

        # Signature
        _create_signature(self.window)

    def _save(self):
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("تحذير", "يرجى إدخال اسم الصنف")
            return

        self.db.update_item(
            self.item_id,
            name,
            self.status_var.get(),
            self.number_var.get().strip(),
            self.unit_var.get().strip(),
            self.notes_var.get().strip()
        )
        messagebox.showinfo("نجاح", "تم تعديل الصنف بنجاح")
        if self.on_updated:
            self.on_updated()
        self.window.destroy()


# ===== Warehouse Calculations =====

def _warehouse_number(value):
    """Convert Excel-like numeric cell content to a number when possible."""
    text = str(value or "").strip().replace(",", "")
    if not text:
        return 0.0, False
    try:
        return float(text), True
    except (TypeError, ValueError):
        return 0.0, False


def _warehouse_existing(row):
    """Calculate existing quantity as opening + entries - exits."""
    opening, has_opening = _warehouse_number(row.get("opening"))
    entry, has_entry = _warehouse_number(row.get("entry"))
    exit_qty, has_exit = _warehouse_number(row.get("exit"))
    if not (has_opening or has_entry or has_exit):
        return str(row.get("existing", "") or "")
    result = opening + entry - exit_qty
    return str(int(result)) if result.is_integer() else str(result)


# ===== Warehouse Register Window =====

class WarehouseWindow:
    """Display the imported warehouse register without requiring Excel."""

    def __init__(self, parent):
        self.parent = parent
        self.window = tk.Toplevel(parent)
        self.window.title("سجل المخزن")
        self.window.geometry("1050x650")
        self.window.configure(bg="#f5f5f5")
        self.window.transient(parent)
        _set_window_icon(self.window)
        self._create_widgets()
        self._load_data()

    def _create_widgets(self):
        _add_watermark(self.window, 1050, 650)
        title = tk.Label(self.window, text="سجل المخزن",
                         font=("Arial", 20, "bold"),
                         bg="#f5f5f5", fg="#2c3e50")
        title.pack(pady=12)

        bar = tk.Frame(self.window, bg="#f5f5f5")
        bar.pack(fill="x", padx=20, pady=(0, 8))
        tk.Label(bar, text="بحث في اسم الصنف أو الملاحظات:",
                 font=("Arial", 11), bg="#f5f5f5").pack(side="right", padx=6)
        self.search_var = tk.StringVar()
        entry = tk.Entry(bar, textvariable=self.search_var,
                         font=("Arial", 11), width=38)
        entry.pack(side="right", padx=6)
        entry.bind("<KeyRelease>", lambda e: self._filter())

        frame = tk.Frame(self.window, bg="#f5f5f5")
        frame.pack(fill="both", expand=True, padx=20, pady=5)
        columns = ("block", "name", "opening", "entry", "exit", "existing", "notes")
        self.tree = ttk.Treeview(frame, columns=columns, show="headings")
        headings = {
            "block": "رقم السجل", "name": "اسم الصنف",
            "opening": "الكمية الافتتاحية", "entry": "دخول",
            "exit": "خروج", "existing": "الكمية الموجودة", "notes": "ملاحظات"
        }
        widths = {"block": 85, "name": 220, "opening": 125,
                  "entry": 80, "exit": 80, "existing": 125, "notes": 220}
        for col in columns:
            self.tree.heading(col, text=headings[col])
            self.tree.column(col, width=widths[col], anchor="center")
        scroll_y = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        scroll_x = ttk.Scrollbar(frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scroll_y.grid(row=0, column=1, sticky="ns")
        scroll_x.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.tree.bind("<Double-1>", lambda _event: self._edit_selected())
        actions = tk.Frame(self.window, bg="#f5f5f5")
        actions.pack(pady=(2, 6))
        tk.Button(actions, text="تعديل الصف المحدد", font=("Arial", 11, "bold"),
                  bg="#3498db", fg="white", width=18,
                  command=self._edit_selected).pack(side="left", padx=6)
        tk.Button(actions, text="حفظ سجل المخزن", font=("Arial", 11, "bold"),
                  bg="#27ae60", fg="white", width=18,
                  command=self._save_data).pack(side="left", padx=6)
        tk.Button(actions, text="طباعة تقرير جدول", font=("Arial", 11, "bold"),
                  bg="#16a085", fg="white", width=18,
                  command=lambda: _print_warehouse_report(self.data)).pack(side="left", padx=6)
        _create_signature(self.window)

    def _data_path(self):
        return os.path.join(_get_data_dir(), WAREHOUSE_JSON)

    def _load_data(self):
        path = self._data_path()
        try:
            if not os.path.exists(path):
                shutil.copyfile(os.path.join(_get_script_dir(), WAREHOUSE_JSON), path)
            with open(path, "r", encoding="utf-8") as f:
                self.data = json.load(f)
            for block in self.data.get("blocks", []):
                for row in block.get("rows", []):
                    row["existing"] = _warehouse_existing(row)
        except Exception:
            self.data = {"blocks": []}
            messagebox.showerror("خطأ", "تعذر تحميل سجل المخزن المدمج")
        self._filter()

    def _save_data(self):
        try:
            with open(self._data_path(), "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("تم الحفظ", "تم حفظ بيانات سجل المخزن بنجاح")
        except Exception as exc:
            messagebox.showerror("خطأ", f"تعذر حفظ سجل المخزن:\n{exc}")

    def _edit_selected(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("تعديل", "اختر صفًا أولًا أو اضغط مرتين على الصف")
            return
        tags = self.tree.item(selected[0]).get("tags", ())
        if len(tags) >= 2:
            WarehouseRowEditor(self, int(tags[0]), int(tags[1]))

    def _filter(self):
        query = self.search_var.get().strip().lower()
        for item in self.tree.get_children():
            self.tree.delete(item)
        serial = 1
        for block_no, block in enumerate(self.data.get("blocks", []), 1):
            for row_no, row in enumerate(block.get("rows", [])):
                current_serial = serial
                serial += 1
                existing = _warehouse_existing(row)
                values = [row.get("name", ""), row.get("opening", ""),
                          row.get("entry", ""), row.get("exit", ""),
                          existing, row.get("notes", "")]
                haystack = " ".join(str(v) for v in values).lower()
                if query and query not in haystack:
                    continue
                self.tree.insert("", "end", values=[current_serial] + values,
                                 tags=(str(block_no - 1), str(row_no)))


# ===== Warehouse Row Editor =====

class WarehouseRowEditor:
    """Edit and persist one row from the embedded warehouse register."""

    def __init__(self, parent, block_no, row_no):
        self.parent = parent
        self.block_no = block_no
        self.row_no = row_no
        self.window = tk.Toplevel(parent.window)
        self.window.title("تعديل بيانات سجل المخزن")
        self.window.geometry("560x430")
        self.window.configure(bg="#f5f5f5")
        self.window.transient(parent.window)
        self.window.grab_set()
        _set_window_icon(self.window)
        row = parent.data["blocks"][block_no]["rows"][row_no]
        self.vars = []
        labels = [("name", "اسم الصنف"), ("opening", "الكمية الافتتاحية"),
                  ("entry", "دخول"), ("exit", "خروج"), ("notes", "ملاحظات")]
        form = tk.Frame(self.window, bg="#f5f5f5")
        form.pack(fill="both", expand=True, padx=35, pady=20)
        for index, (key, label) in enumerate(labels):
            tk.Label(form, text=label + ":", font=("Arial", 12),
                     bg="#f5f5f5", anchor="e", width=18).grid(
                         row=index, column=1, padx=8, pady=8, sticky="e")
            var = tk.StringVar(value=str(row.get(key, "") or ""))
            self.vars.append((key, var))
            tk.Entry(form, textvariable=var, font=("Arial", 12), width=30).grid(
                row=index, column=0, padx=8, pady=8, sticky="ew")
        buttons = tk.Frame(self.window, bg="#f5f5f5")
        buttons.pack(pady=8)
        tk.Button(buttons, text="حفظ", font=("Arial", 12, "bold"),
                  bg="#27ae60", fg="white", width=12,
                  command=self._save).pack(side="left", padx=8)
        tk.Button(buttons, text="إلغاء", font=("Arial", 12, "bold"),
                  bg="#e74c3c", fg="white", width=12,
                  command=self.window.destroy).pack(side="left", padx=8)
        _create_signature(self.window)

    def _save(self):
        row = self.parent.data["blocks"][self.block_no]["rows"][self.row_no]
        for key, var in self.vars:
            row[key] = var.get().strip()
        row["existing"] = _warehouse_existing(row)
        self.parent._save_data()
        self.parent._filter()
        self.window.destroy()


# ===== Main Application =====

class MainApplication:
    """Main application window"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title(APP_TITLE)
        self.root.geometry("850x620")
        self.root.configure(bg="#f5f5f5")
        self.root.resizable(True, True)

        _set_window_icon(self.root)

        # Center window
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = (screen_width - 850) // 2
        y = (screen_height - 620) // 2
        self.root.geometry(f"+{x}+{y}")

        self.db = DatabaseManager()
        self.current_items = []

        self._create_widgets()

    def _create_widgets(self):
        # Watermark
        _add_watermark(self.root, 850, 620)

        # Signature requested at the upper-left of the main screen.
        top_signature = tk.Frame(self.root, bg="#f5f5f5")
        top_signature.place(relx=0.02, rely=0.02, anchor="nw")
        tk.Label(top_signature, text=SIGNATURE_LINE1,
                 font=("Arial", 12, "bold"), bg="#f5f5f5",
                 fg="#2c3e50", anchor="w").pack(anchor="w")
        tk.Label(top_signature, text=SIGNATURE_LINE2,
                 font=("Arial", 11, "bold"), bg="#f5f5f5",
                 fg="#2c3e50", anchor="w").pack(anchor="w")

        # Title
        title = tk.Label(self.root, text=APP_TITLE,
                         font=("Arial", 22, "bold"),
                         bg="#f5f5f5", fg="#2c3e50")
        title.pack(pady=20)

        # Subtitle
        subtitle = tk.Label(self.root, text="إدارة الحرب الإلكترونية - علم إيمان تطور",
                            font=("Arial", 12),
                            bg="#f5f5f5", fg="#7f8c8d")
        subtitle.pack(pady=5)

        # Main action icons
        icon_frame = tk.Frame(self.root, bg="#f5f5f5")
        icon_frame.pack(pady=40)

        # Add button
        add_frame = tk.Frame(icon_frame, bg="#f5f5f5")
        add_frame.pack(side="left", padx=30)

        add_btn = tk.Button(add_frame, text="➕", font=("Arial", 40),
                             bg="#2ecc71", fg="white", width=5, height=2,
                             relief="groove", cursor="hand2",
                             command=self._open_add_window)
        add_btn.pack()

        add_label = tk.Label(add_frame, text="إضافة صنف",
                              font=("Arial", 12, "bold"),
                              bg="#f5f5f5", fg="#27ae60")
        add_label.pack(pady=5)

        # Search button
        search_frame = tk.Frame(icon_frame, bg="#f5f5f5")
        search_frame.pack(side="left", padx=30)

        search_btn = tk.Button(search_frame, text="🔍", font=("Arial", 40),
                                bg="#3498db", fg="white", width=5, height=2,
                                relief="groove", cursor="hand2",
                                command=self._open_search_window)
        search_btn.pack()

        search_label = tk.Label(search_frame, text="البحث عن صنف",
                                 font=("Arial", 12, "bold"),
                                 bg="#f5f5f5", fg="#2980b9")
        search_label.pack(pady=5)

        # Inactive equipment button
        inactive_frame = tk.Frame(icon_frame, bg="#f5f5f5")
        inactive_frame.pack(side="left", padx=20)
        inactive_btn = tk.Button(inactive_frame, text="⚠️", font=("Arial", 40),
                                 bg="#c0392b", fg="white", width=5, height=2,
                                 relief="groove", cursor="hand2",
                                 command=self._open_inactive_window)
        inactive_btn.pack()
        inactive_label = tk.Label(inactive_frame, text="المعدات العاطلة",
                                  font=("Arial", 12, "bold"),
                                  bg="#f5f5f5", fg="#c0392b")
        inactive_label.pack(pady=5)

        # Warehouse register button
        warehouse_frame = tk.Frame(icon_frame, bg="#f5f5f5")
        warehouse_frame.pack(side="left", padx=20)
        warehouse_btn = tk.Button(warehouse_frame, text="📦", font=("Arial", 40),
                                  bg="#8e44ad", fg="white", width=5, height=2,
                                  relief="groove", cursor="hand2",
                                  command=self._open_warehouse_window)
        warehouse_btn.pack()
        warehouse_label = tk.Label(warehouse_frame, text="سجل المخزن",
                                   font=("Arial", 12, "bold"),
                                   bg="#f5f5f5", fg="#8e44ad")
        warehouse_label.pack(pady=5)

        # Print-all button
        all_print_frame = tk.Frame(icon_frame, bg="#f5f5f5")
        all_print_frame.pack(side="left", padx=20)
        all_print_btn = tk.Button(all_print_frame, text="🖨️", font=("Arial", 40),
                                  bg="#16a085", fg="white", width=5, height=2,
                                  relief="groove", cursor="hand2",
                                  command=self._print_all)
        all_print_btn.pack()
        all_print_label = tk.Label(all_print_frame, text="طباعة الكل",
                                   font=("Arial", 12, "bold"),
                                   bg="#f5f5f5", fg="#16a085")
        all_print_label.pack(pady=5)

        warehouse_print_frame = tk.Frame(self.root, bg="#f5f5f5")
        warehouse_print_frame.pack(pady=(0, 8))
        warehouse_print_btn = tk.Button(
            warehouse_print_frame, text="📋  طباعة تقرير سجل المخزن (جدول)",
            font=("Arial", 12, "bold"), bg="#1abc9c", fg="white",
            width=34, height=2, relief="groove", cursor="hand2",
            command=self._print_warehouse)
        warehouse_print_btn.pack()

        # Items count
        self.stats_label = tk.Label(self.root, text="",
                                     font=("Arial", 12),
                                     bg="#f5f5f5", fg="#7f8c8d")
        self.stats_label.pack(pady=5)
        self._update_stats()

        # Items table (show all items)
        tree_frame = tk.Frame(self.root, bg="#f5f5f5")
        tree_frame.pack(pady=10, fill="both", expand=True, padx=20)

        style = ttk.Style()
        style.configure("Main.Treeview", font=("Arial", 11), rowheight=30)
        style.configure("Main.Treeview.Heading", font=("Arial", 12, "bold"))
        style.map("Main.Treeview",
                  background=[('selected', '#3498db')],
                  foreground=[('selected', 'white')])

        columns = ("id", "name", "status", "number", "unit", "notes")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings",
                                  style="Main.Treeview")

        self.tree.heading("id", text="المعرف")
        self.tree.heading("name", text="اسم الصنف")
        self.tree.heading("status", text="الحالة")
        self.tree.heading("number", text="الرقم")
        self.tree.heading("unit", text="الوحدة")
        self.tree.heading("notes", text="ملاحظات")

        self.tree.column("id", width=60, anchor="center")
        self.tree.column("name", width=150, anchor="center")
        self.tree.column("status", width=80, anchor="center")
        self.tree.column("number", width=100, anchor="center")
        self.tree.column("unit", width=100, anchor="center")
        self.tree.column("notes", width=180, anchor="center")

        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.tree.bind("<Double-1>", self._on_double_click)

        # Bottom action buttons
        bottom_frame = tk.Frame(self.root, bg="#f5f5f5")
        bottom_frame.pack(pady=10)

        edit_btn = tk.Button(bottom_frame, text="✏️ تعديل", font=("Arial", 11, "bold"),
                              bg="#f39c12", fg="white", width=12, height=2,
                              command=self._edit_selected)
        edit_btn.pack(side="left", padx=10)

        print_btn = tk.Button(bottom_frame, text="🖨️ طباعة", font=("Arial", 11, "bold"),
                               bg="#2980b9", fg="white", width=12, height=2,
                               command=self._print_selected)
        print_btn.pack(side="left", padx=10)

        delete_btn = tk.Button(bottom_frame, text="🗑️ حذف", font=("Arial", 11, "bold"),
                                bg="#e74c3c", fg="white", width=12, height=2,
                                command=self._delete_selected)
        delete_btn.pack(side="left", padx=10)

        refresh_btn = tk.Button(bottom_frame, text="🔄 تحديث", font=("Arial", 11, "bold"),
                                 bg="#95a5a6", fg="white", width=12, height=2,
                                 command=self._show_all_items)
        refresh_btn.pack(side="left", padx=10)

        # Signature at bottom
        _create_signature(self.root)

    def _update_stats(self):
        count = self.db.get_count()
        self.stats_label.config(text=f"إجمالي الأصناف: {count}")

    def _show_all_items(self):
        self.current_items = self.db.get_all_items()
        self._populate_tree(self.current_items)
        self._update_stats()

    def _populate_tree(self, items):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for item in items:
            self.tree.insert("", "end", values=item)

    def _on_double_click(self, event):
        self._edit_selected()

    def _get_selected_item(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("تحذير", "يرجى اختيار صنف أولاً")
            return None
        item_values = self.tree.item(selection[0])["values"]
        return item_values

    def _open_add_window(self):
        AddItemWindow(self.root, self.db, on_added=self._on_item_added)

    def _on_item_added(self):
        self._show_all_items()

    def _open_search_window(self):
        SearchWindow(self.root, self.db, on_refresh=self._show_all_items)

    def _open_inactive_window(self):
        SearchWindow(self.root, self.db, on_refresh=self._show_all_items,
                     inactive_only=True)

    def _open_warehouse_window(self):
        WarehouseWindow(self.root)

    def _edit_selected(self):
        item_values = self._get_selected_item()
        if not item_values:
            return
        item_id = item_values[0]
        EditItemWindow(self.root, self.db, item_id, self._on_item_updated)

    def _on_item_updated(self):
        self._show_all_items()

    def _print_selected(self):
        item_values = self._get_selected_item()
        if not item_values:
            return
        _print_item(item_values)

    def _print_all(self):
        try:
            _print_all_items(self.db.get_all_items())
        except Exception as exc:
            messagebox.showerror("خطأ في طباعة الكل", f"تعذر إنشاء معاينة PDF:\n{exc}")

    def _print_warehouse(self):
        try:
            warehouse = WarehouseWindow(self.root)
            warehouse.window.withdraw()
            warehouse.window.update_idletasks()
            _print_warehouse_report(warehouse.data)
            warehouse.window.destroy()
        except Exception as exc:
            messagebox.showerror("خطأ في تقرير سجل المخزن", f"تعذر إنشاء معاينة PDF:\n{exc}")

    def _delete_selected(self):
        item_values = self._get_selected_item()
        if not item_values:
            return
        item_id = item_values[0]
        name = item_values[1]
        if messagebox.askyesno("تأكيد", f"هل تريد حذف الصنف: {name}؟"):
            self.db.delete_item(item_id)
            self._show_all_items()

    def run(self):
        self._show_all_items()
        self.root.mainloop()


# ===== Main Entry Point =====

if __name__ == "__main__":
    app = MainApplication()
    app.run()
