# NXC Card Builder

An app for Windows, macOS and Linux that puts your own copy of each game on your Next's SD card, beside its patch,
so that NXC Games has it ready to play. It looks like NXC Games on the Next, and plays the same clips.

1. Set the card up with `INSTALL.NEX` on the Next, as the main README says, then put the card in your computer.
2. Open NXC Card Builder. It finds the card by itself.
3. Drop the folder or the zip your games are in on its window, or on Windows on the program's icon (or press F
   for a folder, Z for a zip). A whole collection is fine, zips inside zips too, as TOSEC's packs are. On Linux
   under Wayland the window takes no drops (winit has none there), and a Mac's app icon takes none: press F or Z.
4. It lists every game it found that the card does not have yet. Press ENTER to copy them.

**Games on a second card?** If `INSTALL.NEX` put your games on a library card (its key 5), put that card in: it is the one
the games go on. Choose the Next's system card instead and the app opens its library card, if that is in too (it knows it
by the identity INSTALL gave the pair), or says which drive's card to put in. An `nxc` folder left on the system card from
before is not used, as the Next does not read it.

It reads each patch on the card for the files that patch accepts (every `.nxc` holds their names, lengths and MD5s in
the clear), looks through your games for those exact files, whatever they are called, and copies each one into its
game's folder under the name the patch gives it. Only a file of a length some patch accepts is read, so even a large
collection takes seconds.

What it never does:

- download a game, or take one from anywhere but the folder or zip you give it;
- change or delete one of your files, on the computer or on the card: a copy goes in under a temporary name, is
  checked, then renamed, and never over a file already there. The one file it removes is the launcher's own cache,
  `nxc/LAUNCH.DAT`, which NXC Games makes again, so that it looks at every folder and sees the new games at once;
- copy a patch, its `.nfo` or its picture pack (`.nxb`): those come with `INSTALL.NEX` or an update, and it leaves
  them as they are (tested with 3D Stock Car 1.2 and its pack, 2026-12-16).

| Key | |
|---|---|
| ENTER | copy the games found |
| 0 | the next list: to copy, all, not found, on the card |
| I or SPACE | what a game needs, and where its file was found |
| F, Z | look in another folder, or a zip |
| C | another card |
| ESC | back, or quit |

Up and down, 6 and 7, and the mouse wheel move; page up and down, 5 and 8, move a page. A click chooses.

## Building

It is built inside this repository, because it takes the launcher's art from `firmware/launcher_art.asm`:

    cd cardbuilder
    cargo build --release        # target/release/nxc-cardbuilder
    cargo test                   # against the published patches and tests/vectors/show

Without a window, for testing:

    nxc-cardbuilder --check CARD [GAMES] [--copy]

reads the card and decodes every clip, looks through GAMES, and says what it would copy (with `--copy`, copies it).
`nxc-cardbuilder CARD [GAMES]` opens the app on that card, looking through GAMES.

## Releases

Built and signed locally, as OverSpec is (GitHub only builds and tests a pull request that changes the app, and keeps
the three unsigned builds of that run for trying):

- **Windows**, on this PC with the code signing token plugged in:

      cd cardbuilder
      cargo build --release --target x86_64-pc-windows-gnu
      cp target/x86_64-pc-windows-gnu/release/nxc-cardbuilder.exe "target/NXC Card Builder.exe"
      packaging/sign-windows.sh target/signed "target/NXC Card Builder.exe"

  Before using the token, check that no other release (OverSpec's) is signing with it: two at once can cost PIN
  tries, and the token locks for good after a few.

  `sign-windows.sh` is OverSpec's `release/sign-windows.sh` with the card builder's name in the signature: it signs,
  timestamps and verifies, reading the token's PIN from the file made for OverSpec.
  Windows itself can check it on the Windows VM (`signtool verify /pa`), as OverSpec's release does; stop the VM
  afterwards.
- **macOS**, on the Mac mini, from a checkout of this repository, with its screen unlocked:

      cardbuilder/packaging/build-mac.sh VERSION

  one app for Apple silicon and Intel, signed with the Developer ID ("Developer ID Application: Hulofuse llc
  (LGEA525PX7)"), notarised with the `overspec-notary` keychain profile and stapled, as OverSpec's Mac packages
  are; it stops unless Gatekeeper accepts it as notarised, then zips it.
- **Linux**, on this PC with Docker:

      cardbuilder/packaging/build-linux.sh VERSION

  built on Ubuntu 22.04, so it starts on any Linux with glibc 2.35 or newer (a build here on Arch needs Arch's
  glibc). It checks that, and that the app links only the C library, then puts it in a `.tar.gz`.

The three, with their `SHA256SUMS`, go on a release of their own, tagged `cardbuilder-vVERSION` and never marked
Latest: the main README's installer link is `releases/latest/download/nxc-install.zip`, and `pages.yml` publishes an
nxc release (and the updates site) for any other tag. Then move the main README's `[cb-...]` download links to the
new release.
