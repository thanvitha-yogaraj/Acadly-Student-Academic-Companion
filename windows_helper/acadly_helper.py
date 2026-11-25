
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import requests

ACADLY_URL = "http://127.0.0.1:8000"
UPLOAD_URL = f"{ACADLY_URL}/helper/upload/"

CATEGORIES = [
    "Textbook",
    "Notes",
    "Question Paper",
    "Assignment",
    "Study Material",
]

selected_file = None


def choose_file():
    global selected_file

    path = filedialog.askopenfilename(parent=root)

    if path:
        selected_file = path
        file_label.config(text=os.path.basename(path))


def upload_file():
    print("UPLOAD BUTTON CLICKED")
    messagebox.showinfo("Debug", "Upload button clicked!")
    token = token_entry.get().strip()
    subject = subject_entry.get().strip()
    category = category_box.get()

    if not selected_file:
        messagebox.showwarning(
            "Acadly",
            "Please select a document."
        )
        return

    if not token or not subject or not category:
        messagebox.showwarning(
            "Acadly",
            "Please fill in all fields."
        )
        return

    upload_button.config(
        state="disabled",
        text="Uploading..."
    )
    status_label.config(text="Sending document to Acadly...")
    root.update_idletasks()

    try:
        with open(selected_file, "rb") as document:
            response = requests.post(
                UPLOAD_URL,
                data={
                    "token": token,
                    "subject_name": subject,
                    "category": category,
                },
                files={
                    "file": (
                        os.path.basename(selected_file),
                        document,
                    )
                },
                timeout=120,
            )

        if response.ok:
            messagebox.showinfo(
                "Upload successful",
                "Your document has been uploaded to Acadly!"
            )
            status_label.config(text="Upload completed successfully.")
            token_entry.delete(0, tk.END)

        else:
            try:
                error_message = response.json().get(
                    "error",
                    response.text
                )
            except ValueError:
                error_message = response.text

            messagebox.showerror(
                "Upload failed - Debug",
                f"Status code: {response.status_code}\n\n"
                f"Server response:\n{response.text}"
            )

            status_label.config(text="Upload failed.")

    except requests.RequestException as error:
        messagebox.showerror(
            "Connection error",
            f"Could not connect to Acadly.\n\n{error}"
        )
        status_label.config(text="Connection failed.")

    except OSError as error:
        messagebox.showerror(
            "File error",
            str(error)
        )
        status_label.config(text="Could not read the selected file.")

    finally:
        upload_button.config(
            state="normal",
            text="Upload to Acadly"
        )


root = tk.Tk()
root.title("Acadly Windows Helper")
root.geometry("460x440")
root.resizable(False, False)

heading = tk.Label(
    root,
    text="Send Documents to Acadly",
    font=("Arial", 18, "bold")
)
heading.pack(pady=20)

tk.Button(
    root,
    text="Choose Document",
    command=choose_file,
    width=24
).pack(pady=8)

file_label = tk.Label(
    root,
    text="No document selected",
    wraplength=420
)
file_label.pack(pady=8)

tk.Label(
    root,
    text="Temporary Upload Token"
).pack(pady=(15, 5))

token_entry = tk.Entry(
    root,
    width=48,
    show="*"
)
token_entry.pack()

tk.Label(
    root,
    text="Subject Name"
).pack(pady=(15, 5))

subject_entry = tk.Entry(
    root,
    width=48
)
subject_entry.pack()

tk.Label(
    root,
    text="Resource Category"
).pack(pady=(15, 5))

category_box = ttk.Combobox(
    root,
    values=CATEGORIES,
    state="readonly",
    width=35
)
category_box.current(1)
category_box.pack()

upload_button = tk.Button(
    root,
    text="Upload to Acadly",
    command=upload_file,
    width=24,
    height=2,
    bg="#2563eb",
    fg="white"
)
upload_button.pack(pady=22)

status_label = tk.Label(
    root,
    text="Ready to upload",
    fg="gray"
)
status_label.pack()

root.mainloop()
