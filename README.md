# Калькулятор «Пишущая машинка»

Калькулятор с клавишами и звуком старой печатной машинки (GTK4 + Python, Flatpak).

## Установка (Flatpak)
```bash
flatpak remote-add --if-not-exists --user flathub https://flathub.org/repo/flathub.flatpakrepo
flatpak install --user -y flathub org.gnome.Platform//49
# файл из Release переименуйте в typewriter-calc.flatpak (или укажите полное имя)
flatpak install --user ./io.github.romanov.TypewriterCalc-v0.1.0-x86_64.flatpak
flatpak run io.github.romanov.TypewriterCalc
```

## Сборка
```bash
flatpak-builder --disable-rofiles-fuse --force-clean --repo=repo build-dir io.github.romanov.TypewriterCalc.yml
flatpak build-bundle repo typewriter-calc.flatpak io.github.romanov.TypewriterCalc master
```
Автосборка: тег `v*` → GitHub Actions собирает `.flatpak` и прикрепляет к Release.
