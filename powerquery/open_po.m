// Power Query version of the validation + pivot (Excel: Data > Get Data > Blank Query > Advanced Editor).
// Not run here: test it in your own Excel. Change Folder to your data folder.
let
    Folder   = "C:\poc\data\",
    Control  = Json.Document(File.Contents(Folder & "control_totals.json")),
    Source   = Csv.Document(File.Contents(Folder & "sap_export.csv"), [Delimiter=";", Encoding=65001]),
    Headers  = Table.PromoteHeaders(Source),
    Expected = {"PO_Number","PO_Item","Vendor_ID","Vendor_Name","Plant","Delivery_Date","Open_Qty","Net_Price","Currency","Open_Value"},
    Layout   = if Table.ColumnNames(Headers) = Expected then Headers else error "C02 Column layout changed",
    Fresh    = if Control[extract_date] = Date.ToText(DateTime.Date(DateTime.LocalNow()), "yyyy-MM-dd")
               then Layout else error "C03 Extract is not from today",
    Counted  = if Table.RowCount(Fresh) = Control[row_count] then Fresh else error "C04 Row count differs from SAP",
    NoBlank  = if Table.RowCount(Table.SelectRows(Counted, each List.Contains(Record.FieldValues(_), ""))) = 0
               then Counted else error "C05 Empty mandatory field",
    Typed    = Table.TransformColumnTypes(NoBlank,
                 {{"Delivery_Date", type date}, {"Open_Qty", Int64.Type},
                  {"Net_Price", Currency.Type}, {"Open_Value", Currency.Type}}, "en-US"),
    Buffered = Table.Buffer(Typed),
    Valid    = if Table.RowCount(Table.SelectRowsWithErrors(Buffered)) = 0 then Buffered else error "C06 Invalid date or number",
    Unique   = if Table.RowCount(Table.Distinct(Valid, {"PO_Number","PO_Item"})) = Table.RowCount(Valid)
               then Valid else error "C07 Duplicate PO line",
    Maths    = if Table.RowCount(Table.SelectRows(Unique, each [Open_Qty] * [Net_Price] <> [Open_Value])) = 0
               then Unique else error "C08 Value differs from quantity x price",
    OneCur   = if List.Distinct(Maths[Currency]) = {"EUR"} then Maths else error "C09 Mixed currency",
    Total    = if Number.Round(List.Sum(OneCur[Open_Value]), 2) = Number.Round(Number.FromText(Control[total_open_value], "en-US"), 2)
               then OneCur else error "C10 Total does not reconcile to SAP",
    Bucketed = Table.AddColumn(Total, "Bucket", each
                 let late = Duration.Days(DateTime.Date(DateTime.LocalNow()) - [Delivery_Date]) in
                 if late <= 0 then "Not yet due" else if late <= 7 then "1-7 days late"
                 else if late <= 30 then "8-30 days late" else "Over 30 days late", type text),
    Slim     = Table.SelectColumns(Bucketed, {"Vendor_Name","Bucket","Open_Value"}),
    Pivoted  = Table.Pivot(Slim, {"Not yet due","1-7 days late","8-30 days late","Over 30 days late"},
                 "Bucket", "Open_Value", List.Sum)
in
    Pivoted
