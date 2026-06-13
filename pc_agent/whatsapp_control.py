"""WhatsApp Desktop automation via pyautogui.
Requires WhatsApp Desktop (Windows app) to be installed and logged in.
"""
import time
import subprocess


def send_whatsapp_message(contact: str, message: str) -> str:
    """
    Attempt to send a WhatsApp message via WhatsApp Desktop.
    Opens WhatsApp, searches for contact, opens chat, sends message.
    """
    try:
        import pyautogui
        import pygetwindow as gw
    except ImportError:
        return "pyautogui/pygetwindow not installed. Run: pip install pyautogui pygetwindow"

    try:
        # Try to find WhatsApp window
        wins = [w for w in gw.getAllTitles() if "whatsapp" in w.lower()]

        if not wins:
            # Open WhatsApp
            subprocess.Popen('start "" "whatsapp:"', shell=True)
            time.sleep(4)
            wins = [w for w in gw.getAllTitles() if "whatsapp" in w.lower()]

        if not wins:
            return "WhatsApp Desktop not found. Please install and log in first."

        # Focus WhatsApp
        wa_wins = gw.getWindowsWithTitle(wins[0])
        if wa_wins:
            wa_wins[0].activate()
            time.sleep(0.8)

        # Ctrl+F to open search (in WhatsApp Desktop)
        pyautogui.hotkey("ctrl", "f")
        time.sleep(0.8)

        # Type contact name
        pyautogui.typewrite(contact, interval=0.05)
        time.sleep(1.5)

        # Press Enter to open first result
        pyautogui.press("enter")
        time.sleep(1.0)

        # Click the message input box (bottom of screen)
        screen_w, screen_h = pyautogui.size()
        pyautogui.click(screen_w * 0.6, screen_h * 0.95)
        time.sleep(0.5)

        # Type the message
        pyautogui.typewrite(message, interval=0.04)
        time.sleep(0.3)

        # Send
        pyautogui.press("enter")
        time.sleep(0.5)

        return f"Message sent to {contact}: '{message[:50]}{'...' if len(message)>50 else ''}'"

    except Exception as e:
        return (f"WhatsApp automation failed: {e}. "
                f"Make sure WhatsApp Desktop is installed and you're logged in.")
