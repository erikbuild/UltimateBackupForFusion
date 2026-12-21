# GPLv3 and the project guide

Erik selected GPL-3.0-or-later and approved replacing the two Autodesk utility modules if their source distribution grant could not be verified. The utility headers only grant object-code distribution. Keep the install folder self-contained, preserve the command ID and test the replacement in Fusion.

1. Check the license text against a canonical source. Add the complete license to the repository and the install folder, and identify the grant and copyright in the project and add-in. Keep the Fusion application and SDK external.
2. Pin the distribution contents and event lifecycle in tests. Write original event and diagnostic code using the Fusion API, then verify load, input, validation, execution, cancellation, stop and restart.
3. Capture two or three native-resolution crops in Fusion with a disposable local design. Use the Test project as a safe example and keep account details, private projects and machine paths out of the images.
4. Lead the README with the logo, concise badges, live screenshots and a first backup. Preserve installation, format, recovery, troubleshooting and host-check details in linked guides.
5. Verify links, assets, license and archived contents, run the offline and Fusion checks, and obtain independent review. Merge and push after addressing findings.

## review follow-up

Erik approved replacing the entry point, command registration and configuration after comparison with the installed Autodesk template. Keep the command ID and Git history unchanged. Check the canonical license digest, exercise event cleanup after an error and run the event checks as part of the local Fusion test. Keep callback diagnostics in the log so repeated input events cannot block the dialog.
