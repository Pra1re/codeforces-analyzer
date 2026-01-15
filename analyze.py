import tkinter as tk
from tkinter import ttk, messagebox
import requests
import threading
import datetime
from collections import Counter
import re

class CodeforcesAnalyzerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Codeforces Problem Categorizer")
        self.root.geometry("1100x700")
        self.root.minsize(900, 600)

        # Data Stores
        self.all_problems = []
        self.contest_map = {} # contestId -> {name, startTimeSeconds, year}
        self.all_display_rows = [] # Stores current calculated rows before search filtering
        self.min_year = 2010
        self.max_year = datetime.datetime.now().year
        self.row_details = {} # Map tree item ID to topic text
        
        # UI Styles
        style = ttk.Style()
        style.theme_use('clam')
        style.configure("Treeview", rowheight=25)
        style.configure("TButton", padding=5)

        # --- Layout ---
        
        # 1. Top Control Panel
        control_frame = ttk.Frame(root, padding="10")
        control_frame.pack(fill=tk.X)

        # Fetch Button
        self.fetch_btn = ttk.Button(control_frame, text="Fetch Data from Codeforces", command=self.start_fetch)
        self.fetch_btn.pack(side=tk.LEFT, padx=(0, 20))

        # Status Label
        self.status_var = tk.StringVar(value="Ready")
        self.status_label = ttk.Label(control_frame, textvariable=self.status_var, font=("Segoe UI", 9, "italic"))
        self.status_label.pack(side=tk.LEFT)

        # 2. Filter Panel (Sliders & Options)
        filter_frame = ttk.LabelFrame(root, text="Filters & Categorization", padding="10")
        filter_frame.pack(fill=tk.X, padx=10, pady=5)

        # Timeframe Sliders (Year Range)
        time_frame = ttk.Frame(filter_frame)
        time_frame.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 20))
        
        ttk.Label(time_frame, text="Timeframe (Years):").pack(anchor=tk.W)
        
        self.year_vars = [tk.IntVar(value=self.min_year), tk.IntVar(value=self.max_year)]
        
        slider_cont = ttk.Frame(time_frame)
        slider_cont.pack(fill=tk.X, pady=5)
        
        # Range Start Slider
        self.slider_start = tk.Scale(slider_cont, from_=2010, to=self.max_year, orient=tk.HORIZONTAL, 
                                     variable=self.year_vars[0], command=self.on_filter_change, showvalue=0)
        self.slider_start.pack(side=tk.LEFT, fill=tk.X, expand=True)
        
        self.lbl_year_start = ttk.Label(slider_cont, textvariable=self.year_vars[0], width=5)
        self.lbl_year_start.pack(side=tk.LEFT, padx=5)
        
        ttk.Label(slider_cont, text="-").pack(side=tk.LEFT)
        
        self.lbl_year_end = ttk.Label(slider_cont, textvariable=self.year_vars[1], width=5)
        self.lbl_year_end.pack(side=tk.LEFT, padx=5)

        # Range End Slider
        self.slider_end = tk.Scale(slider_cont, from_=2010, to=self.max_year, orient=tk.HORIZONTAL, 
                                   variable=self.year_vars[1], command=self.on_filter_change, showvalue=0)
        self.slider_end.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Topic Recurrence Option
        topic_frame = ttk.Frame(filter_frame)
        topic_frame.pack(side=tk.LEFT)
        
        ttk.Label(topic_frame, text="Topic Display Mode:").pack(anchor=tk.W)
        self.topic_mode = tk.StringVar(value="All")
        
        modes = [("All Tags", "All"), ("Top 3", "3"), ("Top 5", "5")]
        for text, val in modes:
            ttk.Radiobutton(topic_frame, text=text, variable=self.topic_mode, 
                            value=val, command=self.on_filter_change).pack(side=tk.LEFT, padx=5)

        # 3. Main Split View (Master-Detail)
        paned_window = ttk.PanedWindow(root, orient=tk.HORIZONTAL)
        paned_window.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # -- Left Pane: The Tree (Master) --
        tree_outer_frame = ttk.Frame(paned_window)
        paned_window.add(tree_outer_frame, weight=1)

        # Search Bar for Tree
        search_frame = ttk.Frame(tree_outer_frame)
        search_frame.pack(fill=tk.X, pady=(0, 5))
        ttk.Label(search_frame, text="Search:").pack(side=tk.LEFT, padx=(0, 5))
        
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(search_frame, textvariable=self.search_var)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.search_var.trace("w", lambda *args: self.update_tree_view()) # Auto-filter on type

        # Treeview Container
        tree_container = ttk.Frame(tree_outer_frame)
        tree_container.pack(fill=tk.BOTH, expand=True)

        columns = ("div", "letter", "count")
        self.tree = ttk.Treeview(tree_container, columns=columns, show="headings", selectmode="browse")
        
        self.tree.heading("div", text="Division Name")
        self.tree.column("div", width=120, anchor=tk.W)
        
        self.tree.heading("letter", text="Problem")
        self.tree.column("letter", width=80, anchor=tk.CENTER)
        
        self.tree.heading("count", text="Count")
        self.tree.column("count", width=80, anchor=tk.CENTER)
        
        # Scrollbar for tree
        scrollbar = ttk.Scrollbar(tree_container, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)

        # -- Right Pane: Topic Details (Detail) --
        detail_frame = ttk.LabelFrame(paned_window, text="Topic Analysis (Select a row)", padding="10")
        paned_window.add(detail_frame, weight=1)

        # Container for text + scrollbar
        text_container = ttk.Frame(detail_frame)
        text_container.pack(fill=tk.BOTH, expand=True)

        # Scrollbar for Detail Text
        detail_scroll = ttk.Scrollbar(text_container, orient=tk.VERTICAL)
        
        # Text widget
        self.detail_text = tk.Text(text_container, wrap=tk.WORD, state=tk.DISABLED, 
                                   font=("Segoe UI", 10), bg="#f0f0f0", relief=tk.FLAT, padx=10, pady=10,
                                   yscrollcommand=detail_scroll.set)
        
        # Link scrollbar to text
        detail_scroll.config(command=self.detail_text.yview)
        
        # Pack right side elements
        detail_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.detail_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        self.detail_text.tag_configure("bold", font=("Segoe UI", 10, "bold"))

    def start_fetch(self):
        self.fetch_btn.config(state=tk.DISABLED)
        self.status_var.set("Fetching data from Codeforces API... (This may take a moment)")
        thread = threading.Thread(target=self.fetch_data_thread, daemon=True)
        thread.start()

    def fetch_data_thread(self):
        try:
            # 1. Fetch Contests
            contest_resp = requests.get("https://codeforces.com/api/contest.list?gym=false")
            contest_data = contest_resp.json()
            
            if contest_data['status'] != 'OK':
                raise Exception("Failed to fetch contest list")

            self.contest_map = {}
            
            for c in contest_data['result']:
                start_ts = c.get('startTimeSeconds', 0)
                name = c.get('name', 'Unknown Contest')
                year = datetime.datetime.fromtimestamp(start_ts).year if start_ts else 2000
                
                div = "Other"
                if "Div. 1" in name: div = "Div. 1"
                elif "Div. 2" in name: div = "Div. 2"
                elif "Div. 3" in name: div = "Div. 3"
                elif "Div. 4" in name: div = "Div. 4"
                elif "Educational" in name: div = "Educational"
                elif "Global" in name: div = "Global"
                
                self.contest_map[c['id']] = {
                    'name': name,
                    'year': year,
                    'div': div
                }

            # 2. Fetch Problems
            prob_resp = requests.get("https://codeforces.com/api/problemset.problems")
            prob_data = prob_resp.json()
            
            if prob_data['status'] != 'OK':
                raise Exception("Failed to fetch problems")
                
            self.all_problems = prob_data['result']['problems']
            
            processed_problems = []
            for p in self.all_problems:
                c_id = p.get('contestId')
                if c_id in self.contest_map:
                    info = self.contest_map[c_id]
                    p['year'] = info['year']
                    p['div_name'] = info['div']
                    p['simple_index'] = re.sub(r'\d+', '', p.get('index', '?')) 
                    processed_problems.append(p)
            
            self.all_problems = processed_problems

            self.root.after(0, self.on_fetch_success)

        except Exception as e:
            self.root.after(0, lambda: self.on_fetch_error(str(e)))

    def on_fetch_success(self):
        self.status_var.set(f"Data Loaded! ({len(self.all_problems)} problems found)")
        self.fetch_btn.config(state=tk.NORMAL)
        self.on_filter_change()

    def on_fetch_error(self, msg):
        self.status_var.set("Error occurred.")
        self.fetch_btn.config(state=tk.NORMAL)
        messagebox.showerror("API Error", msg)

    def on_filter_change(self, event=None):
        if not self.all_problems:
            return

        # 1. Get Slider Values
        start_y = min(self.year_vars[0].get(), self.year_vars[1].get())
        end_y = max(self.year_vars[0].get(), self.year_vars[1].get())
        
        self.year_vars[0].set(start_y)
        self.year_vars[1].set(end_y)

        # 2. Filter Problems by Date
        filtered = [p for p in self.all_problems if start_y <= p['year'] <= end_y]
        
        # 3. Group Data
        groups = {}
        for p in filtered:
            key = (p['div_name'], p['simple_index'])
            if key not in groups:
                groups[key] = []
            groups[key].extend(p.get('tags', []))

        # 4. Prepare Display Data
        self.all_display_rows = [] # Reset global list
        topic_mode = self.topic_mode.get()
        
        for (div, letter), tags in groups.items():
            total_problems_in_group = len([x for x in filtered if x['div_name'] == div and x['simple_index'] == letter])
            
            tag_counts = Counter(tags)
            
            if topic_mode == "All":
                sorted_tags = tag_counts.most_common()
            else:
                limit = int(topic_mode)
                sorted_tags = tag_counts.most_common(limit)
            
            self.all_display_rows.append({
                "div": div, 
                "letter": letter, 
                "count": total_problems_in_group, 
                "tags": sorted_tags
            })

        # Sort
        div_order = {"Div. 1": 1, "Div. 2": 2, "Div. 3": 3, "Div. 4": 4, "Educational": 5, "Global": 6, "Other": 99}
        self.all_display_rows.sort(key=lambda x: (div_order.get(x["div"], 99), x["letter"]))

        # 5. Update UI
        self.update_tree_view()
        self.status_var.set(f"Showing {len(self.all_display_rows)} categories for years {start_y}-{end_y}")

    def update_tree_view(self):
        # Clear existing items
        self.row_details = {} 
        for item in self.tree.get_children():
            self.tree.delete(item)

        # Get Search Term
        query = self.search_var.get().lower()

        # Filter & Insert
        for row in self.all_display_rows:
            # Check if search term matches Div or Letter
            if query in row["div"].lower() or query in row["letter"].lower():
                item_id = self.tree.insert("", tk.END, values=(row["div"], row["letter"], row["count"]))
                self.row_details[item_id] = row["tags"]

        # Reset detail view text
        self.detail_text.config(state=tk.NORMAL)
        self.detail_text.delete(1.0, tk.END)
        self.detail_text.insert(tk.END, "Select a category from the left to see topic distribution.")
        self.detail_text.config(state=tk.DISABLED)

    def on_tree_select(self, event):
        selected_items = self.tree.selection()
        if not selected_items:
            return

        item_id = selected_items[0]
        tags = self.row_details.get(item_id, [])
        vals = self.tree.item(item_id, 'values')
        
        header_text = f"Distribution for {vals[0]} - Problem {vals[1]}\n\n"

        self.detail_text.config(state=tk.NORMAL)
        self.detail_text.delete(1.0, tk.END)
        self.detail_text.insert(tk.END, header_text, "bold")
        
        if not tags:
            self.detail_text.insert(tk.END, "No tags found.")
        else:
            for tag, count in tags:
                self.detail_text.insert(tk.END, f"• {tag} ", "bold")
                self.detail_text.insert(tk.END, f"({count} occurrences)\n")
                
        self.detail_text.config(state=tk.DISABLED)

if __name__ == "__main__":
    root = tk.Tk()
    app = CodeforcesAnalyzerApp(root)
    root.mainloop()