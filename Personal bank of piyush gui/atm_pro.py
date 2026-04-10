import tkinter as tk
from tkinter import messagebox
import json
import os
from reportlab.platypus import SimpleDocTemplate, Paragraph
from reportlab.lib.styles import getSampleStyleSheet
import matplotlib.pyplot as plt

FILE = "users.json"

# ---------------- INIT ----------------
if not os.path.exists(FILE):
    with open(FILE, "w") as f:
        json.dump({}, f)

def load_users():
    with open(FILE, "r") as f:
        return json.load(f)

def save_users(data):
    with open(FILE, "w") as f:
        json.dump(data, f, indent=4)

# ---------------- REGISTER ----------------
def register():
    users = load_users()
    user = user_entry.get()
    pin = pin_entry.get()

    if user in users:
        messagebox.showerror("Error", "User already exists")
        return

    users[user] = {"pin": pin, "balance": 0, "history": []}
    save_users(users)
    messagebox.showinfo("Success", "Account created!")

# ---------------- LOGIN ----------------
def login():
    global current_user, data

    users = load_users()
    user = user_entry.get()
    pin = pin_entry.get()

    if user in users and users[user]["pin"] == pin:
        current_user = user
        data = users
        login_frame.pack_forget()
        main_screen()
    else:
        messagebox.showerror("Error", "Invalid credentials")

# ---------------- MAIN SCREEN ----------------
def main_screen():
    global balance_label, entry, history_box, main_frame

    main_frame = tk.Frame(root)
    main_frame.pack()

    tk.Label(main_frame, text=f"Welcome {current_user}",
             font=("Arial", 14)).pack(pady=5)

    balance_label = tk.Label(main_frame,
        text=f"Balance: ₹{data[current_user]['balance']}")
    balance_label.pack()

    entry = tk.Entry(main_frame)
    entry.pack(pady=5)

    tk.Button(main_frame, text="Deposit", command=deposit).pack()
    tk.Button(main_frame, text="Withdraw", command=withdraw).pack()
    tk.Button(main_frame, text="Change PIN", command=change_pin).pack()
    tk.Button(main_frame, text="Show Graph", command=show_graph).pack()
    tk.Button(main_frame, text="Export PDF", command=export_pdf).pack()
    tk.Button(main_frame, text="Logout", command=logout).pack(pady=5)

    history_box = tk.Text(main_frame, height=8, width=40)
    history_box.pack()

# ---------------- FUNCTIONS ----------------
def update():
    balance_label.config(text=f"Balance: ₹{data[current_user]['balance']}")
    save_users(data)

def deposit():
    try:
        amt = float(entry.get())
        data[current_user]["balance"] += amt
        data[current_user]["history"].append(f"+{amt}")
        history_box.insert(tk.END, f"Deposited ₹{amt}\n")
        update()
    except:
        messagebox.showerror("Error", "Invalid amount")

def withdraw():
    try:
        amt = float(entry.get())
        if data[current_user]["balance"] >= amt:
            data[current_user]["balance"] -= amt
            data[current_user]["history"].append(f"-{amt}")
            history_box.insert(tk.END, f"Withdraw ₹{amt}\n")
            update()
        else:
            messagebox.showerror("Error", "Insufficient balance")
    except:
        messagebox.showerror("Error", "Invalid amount")

def change_pin():
    new_pin = entry.get()
    data[current_user]["pin"] = new_pin
    save_users(data)
    messagebox.showinfo("Success", "PIN changed!")

def show_graph():
    history = data[current_user]["history"]
    values = [float(x) for x in history]
    plt.plot(values)
    plt.title("Transaction Graph")
    plt.show()

def export_pdf():
    doc = SimpleDocTemplate("history.pdf")
    styles = getSampleStyleSheet()

    content = []
    for item in data[current_user]["history"]:
        content.append(Paragraph(item, styles["Normal"]))

    doc.build(content)
    messagebox.showinfo("Success", "PDF exported!")

def logout():
    main_frame.pack_forget()
    login_frame.pack()

# ---------------- GUI ----------------
root = tk.Tk()
root.title("ATM PRO 💼")
root.geometry("400x450")

login_frame = tk.Frame(root)
login_frame.pack()

tk.Label(login_frame, text="Username").pack()
user_entry = tk.Entry(login_frame)
user_entry.pack()

tk.Label(login_frame, text="PIN").pack()
pin_entry = tk.Entry(login_frame, show="*")
pin_entry.pack()

tk.Button(login_frame, text="Login", command=login).pack(pady=5)
tk.Button(login_frame, text="Register", command=register).pack()

root.mainloop()