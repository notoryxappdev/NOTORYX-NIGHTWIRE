# Run NIGHTWIRE on Raspberry Pi OS

Install Python 3.11 or newer with venv support. Copy the NIGHTWIRE source into /opt/nightwire and create a virtual environment there. Install the radio SDK for each route using the commands in the project README.

Create a dedicated nightwire system user and group. Give that user read and write access to its USB devices. On Raspberry Pi OS the serial device usually belongs to dialout. Check the actual device owner and group before granting access. Prefer persistent /dev/serial/by-id paths where available.

Create /etc/nightwire/routes.json from the example. Make it readable by the service user. In /etc/nightwire/nightwire.env, set NIGHTWIRE_BOT_TOKEN to your dedicated bot token using KEY=value syntax. Give that file root ownership and mode 0600. Keep both configuration files outside the checkout.

Copy deploy/nightwire.service to /etc/systemd/system/nightwire.service, then run:

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now nightwire.service
systemctl status nightwire.service
sudo journalctl -u nightwire.service -f
```

The service restarts after the process exits with an error. Check the journal if a USB device disappears while the process is still running. After reconnecting it, use `sudo systemctl restart nightwire.service`. To stop the bridge, run `sudo systemctl stop nightwire.service`.
