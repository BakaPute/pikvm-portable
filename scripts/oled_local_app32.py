class LocalOLED:
    """Local page state and bounded SSD1306 writes. No GPIO or power actions."""

    def __init__(self, ticks_diff, framebuffer, icons):
        self.diff = ticks_diff
        self.framebuffer = framebuffer
        self.icons = icons
        self.image = bytearray(1024)
        self.canvas = framebuffer(self.image, 128, 64)
        self.sent = bytearray(1024)
        self.page = self.selection = 0
        self.menu = False
        self.position = self.button = self.down = self.started = None
        self.key = None
        self.scan = 0
        self.invalid = True
        self.network = ("", "", "", "")

    def navigate(self, t, position, button):
        if self.started is None:
            self.started = t
        if self.button is not None and button != self.button:
            if button:
                self.down = t
            elif self.down is not None:
                held = self.diff(t, self.down)
                self.down = None
                if 700 <= held < 2200:
                    if self.menu:
                        self.menu = False
                        self.page = 0
                    else:
                        self.menu = True
                    self.started = t
                elif 0 <= held < 700:
                    if self.menu:
                        self.menu = False
                        self.page = self.selection
                    else:
                        self.menu = True
                        self.selection = self.page
                    self.started = t
        if not button and self.position is not None and position != self.position:
            delta = position - self.position
            if self.menu:
                self.selection = (self.selection + delta) % len(self.icons)
            else:
                self.page = (self.page + delta) % len(self.icons)
            self.started = t
        self.position, self.button = position, button
        limit = 20 if self.menu else 10
        elapsed = max(0, self.diff(t, self.started)) // 1000
        if elapsed >= limit and not button:
            if self.menu:
                self.menu = False
                self.page = 0
            else:
                self.page = (self.page + 1) % len(self.icons)
            self.started = t
            elapsed = 0
        return max(0, limit - elapsed)

    def draw(self, left, gauge, info, online):
        index = self.selection if self.menu else self.page
        key = (self.menu, index, left, gauge, info, online, self.network)
        if key == self.key:
            return
        self.key = key
        self.image[:] = self.icons[index][1 if self.menu else 0]
        self.canvas.fill_rect(100, 54, 28, 10, 0)
        self.canvas.text("%2ds" % left, 102, 55, 1)
        if not online:
            self.canvas.text("!", 118, 2, 1)
        if not self.menu:
            if index == 0:
                self.canvas.fill_rect(2, 21, 124, 26, 0)
                self.canvas.text((info[0] if online else "IP inconnue")[:15], 3, 25, 1)
                self.canvas.text((self.network[0] or "Wi-Fi inconnu")[:15], 3, 40, 1)
            elif index == 1 and gauge:
                self.canvas.fill_rect(2, 22, 124, 26, 0)
                self.canvas.text("%d%%  %.2f V" % (round(gauge[1]), gauge[0]), 3, 30, 1)
            elif index == 2 and online:
                self.canvas.fill_rect(2, 22, 124, 31, 0)
                self.canvas.text(info[1][:15], 3, 25, 1)
                self.canvas.text(info[2][:15], 3, 41, 1)
            elif index == 3 and online:
                self.canvas.fill_rect(2, 22, 124, 31, 0)
                self.canvas.text(info[2][:15], 3, 32, 1)
            elif index == 4 and online:
                self.canvas.fill_rect(2, 22, 124, 32, 0)
                self.canvas.text(info[0][:15], 3, 25, 1)
                self.canvas.text((self.network[0] or "Wi-Fi inconnu")[:15], 3, 42, 1)
            elif index in (5, 6, 7) and online and self.network[index - 4]:
                self.canvas.fill_rect(2, 22, 124, 31, 0)
                self.canvas.text(self.network[index - 4][:15], 3, 32, 1)
        self.scan = 0

    def step(self, address, cmd, send):
        # Short changed spans keep the GPIO17 and UART loops responsive.
        if self.invalid:
            for i in range(1024):
                self.sent[i] = self.image[i] ^ 255
            self.invalid = False
        image, sent = self.image, self.sent
        start = self.scan
        while start < 1024 and image[start] == sent[start]:
            start += 1
        if start == 1024:
            return True
        stop = min(start + 48, (start // 128 + 1) * 128)
        while stop > start + 1 and image[stop - 1] == sent[stop - 1]:
            stop -= 1
        page = start // 128
        cmd(address, 0x21, start % 128, (stop - 1) % 128, 0x22, page, page)
        send(address, b"\x40" + image[start:stop])
        sent[start:stop] = image[start:stop]
        self.scan = stop
        return False
