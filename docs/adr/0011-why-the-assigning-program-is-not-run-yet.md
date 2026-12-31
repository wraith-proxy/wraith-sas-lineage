# Why we didn't run this on a SAS Server ... Yet

`--columns` reads an export of `dictionary.columns`, which lists only the
libraries assigned in the SAS session. A program that assigns every library
registered in metadata would save the person doing it by hand. We wrote one
and have **not run it**: it needs a SAS 9.4 metadata-managed Workspace Server
(for
example from Enterprise Guide). A local session without metadata will not do, nor will
Viya, which has no metadata server.

So the run (#478) and putting the program in the docs (#479) are **skipped,
not done**. The docs give no assigning program: they tell the person to
pre-assign every library the jobs use, which `--columns` needs anyway and
which does not depend on this program.

## Considered options

- Put the program in the usage docs, marked as not run: rejected, a program
  in the instructions gets run as if it worked.
- Hold the release until it can be run: rejected, `--columns` does not depend
  on it.

## What to expect of it

It should run, but do not expect it to assign every library. This is from
reading the code.

- You see only the libraries your identity has `ReadMetadata` on.
- Two libraries can share a libref. The program keeps the first one returned,
  an order that means nothing, and warns. Assign the one you want by `libid=`.
  That is a fault in the metadata which the program only reports.
- A libref already assigned is left as it is, so that a working path library
  is not replaced by a `meta` one, which would hide unregistered tables.
- A bad path, a database credential or an engine the `meta` engine cannot
  handle fails, and that library is missing from the export.
- Assigning everything is slow and noisy. An ordinary job should assign only
  what it needs. An export of every column is the one case for assigning all,
  once, at a quiet time.

## The program

Not run. Not an instruction.

```sas
data _null_;
  length uri $256 id $17 libref $8 name firstname $256;
  declare hash queued();
  queued.defineKey('libref');
  queued.defineData('firstname');
  queued.defineDone();
  call missing(libref, firstname);

  q = "omsobj:SASLibrary?@Id contains '.'";
  nobj = metadata_getnobj(q, 1, uri);
  if nobj <= 0 then putlog "ERROR: no libraries returned. " nobj=;
  do n = 1 to nobj;
    rc = metadata_getnobj(q, n, uri);
    call missing(id, libref, name, firstname);
    rc = metadata_getattr(uri, "Id", id);
    rc = metadata_getattr(uri, "Libref", libref);
    rc = metadata_getattr(uri, "Name", name);
    libref = upcase(libref);

    if libref = '' then putlog "NOTE: no libref, skipped " name=;
    else if libref(libref) = 0 then
      putlog "NOTE: already assigned, skipped " libref= name=;
    else if queued.find() = 0 then
      putlog "WARNING: libref clash, skipped " libref= name= "kept=" firstname;
    else do;
      firstname = name;
      rc = queued.add();
      call execute(catx(' ', 'libname', libref,
        'meta libid=', quote(strip(id)), ';'));
    end;
  end;
run;
```

## When this changes

Run it on such a server, check the log for `ERROR` and for `libref clash`, and
record only whether it works and what failed, with no facts about any estate.
If it works, it goes into `docs/usage.md` after the pre-assign step, with the
warnings above.
