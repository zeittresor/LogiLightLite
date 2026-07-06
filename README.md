# LogiLightLite

Version: 0.3.5

Small unofficial hobby utility for Logitech G203/G102 lighting. It was made to set the mouse lighting without keeping Logitech G HUB running.

<img width="985" height="373" alt="logi_mouse1" src="https://github.com/user-attachments/assets/49592709-27d2-42b5-b00b-5488ecbf16a3" />

<img width="521" height="645" alt="logi_mouse2" src="https://github.com/user-attachments/assets/50a8996b-ce58-4655-9653-bec892c7a60a" />

## Windows

1. Install Python 3.10 or newer.
2. Run `install_windows.bat`.
3. The installer installs the portable OpenRGB backend automatically.
4. Use `run_windows_admin.bat` if normal mode cannot change the mouse.

For the saved profile without opening the GUI:

```bat
apply_saved_profile_admin.bat
```

## Notes

- Default UI language is English; German and French are available in the app.
- G203 LIGHTSYNC on Windows usually works best through OpenRGB.
- The default effect is `LIGHTSYNC Tripple / 3 zones`.
- The app shows only the color fields needed by the selected effect.
- Advanced view shows OpenRGB path controls and diagnostic logs.
- The app does not need to stay open after a profile was applied.

## License / notice

MIT License. See `LICENSE`.

This is a private hobby project and is not affiliated with Logitech. Logitech names and marks belong to their respective owners. Use at your own risk; no liability is accepted for hardware, software, driver, operating-system, data, or configuration damage.
