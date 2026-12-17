# Animation icons

Place a show in `src/examples/` as a Chrimbus JSON file. The library picks an existing pixel icon from the filename. Unrecognized names get the Pixels icon.

To set a default for everyone, add an entry to [example-icons.json](src/example-icons.json) using the filename without `.json` and an icon name from [covers.ts](src/covers.ts). For example, `"gentle-snowfall": "Snowman"`. No changes to the animation data are needed.

Click an icon in the library or beside the playing show to choose a personal icon. **Use default** removes the override. Repo and public submission choices stay in your browser. Choices for local files stay in the current tab.
