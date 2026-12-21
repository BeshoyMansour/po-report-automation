# Power Automate build guide (not yet built or tested in a tenant)

## Flow A: prepare (Power Automate for desktop, run by the analyst)
1. Run VBScript: `sap\export_report.vbs` (stop on non-zero exit code).
2. Save the export and the SAP control totals into `data\`.
3. Run application: `python pipeline.py prepare`.
4. If the exit code is not 0: show the message, notify the analyst and IT support, stop.
5. Copy `out\` to a SharePoint folder where only the analyst and the flow can write.

## Flow B: release (cloud flow, run by the manager)
1. Trigger: **Manually trigger a flow** (share "run only" with managers).
2. Condition: the triggering user is in the approver list and is not the preparer.
3. Get file content: today's report. Stop if it does not exist.
4. Check a SharePoint log that today's report has not already been sent.
5. **Send an email (V2)** with the report attached.
6. Add a row to the log: time, user, file, recipients.

Scheduling, unattended runs and starting a desktop flow from the cloud usually need a premium licence.
Check with IT which connectors the data loss prevention policy allows.
