# GeoNetwork endpoint audit

Probed on 2026-12-09 with `python scripts/audit_geonetwork_endpoints.py probe`,
classified with `report` and applied with `apply --write`. Each endpoint URL got one
GET with `Accept: application/xml, application/json`, TLS verification on and no
automatic redirects. A redirect that did not go to a sign-in page was probed again
at its target. Per-endpoint rows: `geonetwork_endpoints_audit.csv`.

- Records with `software.id: geonetwork`: 714
- Endpoints checked: 3982
- Endpoints dropped: 833 in 317 records

## Dropped, by endpoint type

| Type | Endpoints |
|---|---:|
| `opensearch` | 246 |
| `geonetwork:query` | 142 |
| `openapi` | 120 |
| `oaipmh20` | 112 |
| `geonetwork:records` | 75 |
| `csw202` | 60 |
| `dcat:xml` | 43 |
| `geonetwork:site` | 14 |
| `ogcrecordsapi` | 14 |
| `geonetwork:selections` | 4 |
| `rest` | 2 |
| `sitemap` | 1 |

## Dropped, by reason

| Reason | Endpoints |
|---|---:|
| answers 404 | 417 |
| redirects to sign-in page | 322 |
| csw202 URL is the GeoNetwork REST API, not a CSW GetCapabilities URL | 34 |
| answers 500: GeoNetwork 3 search API not served | 28 |
| answers 400: needs a record id | 23 |
| answers 503: GeoNetwork 3 search API not served | 6 |
| answers 502: GeoNetwork 3 search API not served | 3 |

## Kept, by reason

403 and 5xx answers, redirect loops and unreachable hosts are left in place:
they may be a block on the probe, a maintenance window or a host problem.

| Reason | Endpoints |
|---|---:|
| answers 200 | 1938 |
| unreachable | 827 |
| answers 403 | 203 |
| redirects to a web page, not the endpoint | 73 |
| answers 503 | 51 |
| answers 500 | 26 |
| answers 502 | 20 |
| answers 307 | 7 |
| answers 400 | 3 |
| answers 513 | 1 |

## Records left with no endpoints

Every endpoint of these records failed. The catalog may have moved to another
host or path; review the record's `link`.

- `data/entities/AR/AR-B/geo/geoarbagovar.yaml`
- `data/entities/AR/AR-E/geo/geoserviciosentreriosgovar.yaml`
- `data/entities/AR/Federal/geo/quesadaconaegovar.yaml`
- `data/entities/BR/BR-BA/geo/metadadoszeebagovbr.yaml`
- `data/entities/BR/BR-MT/geo/geoportalmtimtgovbr.yaml`
- `data/entities/BR/Federal/geo/metadadosanagovbr.yaml`
- `data/entities/BR/Federal/geo/metadadossnirhgovbr.yaml`
- `data/entities/CO/CO-VAC/geo/mgidesccaligovco.yaml`
- `data/entities/DE/DE-BY/geo/geoportalmuenchendegeonetwork.yaml`
- `data/entities/DE/DE-HE/geo/geodatenkatalogfrankfurtde.yaml`
- `data/entities/EC/EC-A/geo/gisuazuayeduec.yaml`
- `data/entities/ES/ES-MD/geo/idemmadridorg.yaml`
- `data/entities/FR/FR-BFC/geo/inspireternumbfcfr.yaml`
- `data/entities/FR/Federal/geo/dataeaufrancefr.yaml`
- `data/entities/FR/Federal/geo/datasetosupytheasfr.yaml`
- `data/entities/FR/Federal/geo/downloaddatagrandlyoncom.yaml`
- `data/entities/FR/Federal/geo/geonetworkdataknaomisfr.yaml`
- `data/entities/IN/Federal/geo/bhuvannrscgovin.yaml`
- `data/entities/IS/Federal/geo/geoabdsis.yaml`
- `data/entities/IT/IT-25/geo/wwwatlanteambientaleit.yaml`
- `data/entities/IT/IT-32/geo/sitcomunebolzanoit.yaml`
- `data/entities/IT/IT-52/geo/datiprovinciapistoiaitgeo.yaml`
- `data/entities/IT/IT-72/geo/sitregionecampaniait.yaml`
- `data/entities/JP/Federal/geo/trackingpostjapanpostjp.yaml`
- `data/entities/NL/Federal/geo/mapsgisvanoordcom.yaml`
- `data/entities/NL/NL-GE/opendata/opendatagelderlandnl.yaml`
- `data/entities/PT/Federal/geo/landsafipmapt.yaml`
- `data/entities/PT/PT-04/geo/idecimttmpt.yaml`
- `data/entities/RU/RU-PRI/geo/geoportalkscnetru.yaml`
- `data/entities/US/US-OK/geo/ogistateokus.yaml`

## Endpoints that redirect to a web page

The endpoint URL redirects to a catalog UI, a home page or a maintenance page,
which answers 200. Kept; the record probably needs a new `link` or status.

- `data/entities/BE/BE-BRU/geo/metadatanaturalsciencesbe.yaml` -> https://metadata.naturalsciences.be/geonetwork/srv/eng/catalog.search#/metadata/portal.opensearch
- `data/entities/BE/Federal/geo/publish4geobegeonetwork.yaml` -> https://publish.geo.be/geonetwork/srv/eng/catalog.search
- `data/entities/BR/BR-CE/geo/geonetworksefinfortalezacegovbr.yaml` -> https://geoip.sefin.fortaleza.ce.gov.br?url=geonetwork.sefin.fortaleza.ce.gov.br
- `data/entities/BR/Federal/geo/geonetworkmmagovbr.yaml` -> https://manutencao.mma.gov.br
- `data/entities/CH/Federal/geo/geonetworkswissdatacubeorg.yaml` -> https://geonetwork.swissdatacube.org/geonetwork/srv/eng/catalog.search
- `data/entities/DE/DE-BW/geo/geodatenfreiburgde.yaml` -> https://www.freiburg.de/pb/,Lde/205243.html
- `data/entities/DE/Federal/geo/gdkgdideorg.yaml` -> https://gdk.gdi-de.org/gdi-de/srv/eng/catalog.search
- `data/entities/DE/Federal/geo/inspirethuenende.yaml` -> https://inspire.thuenen.de/html/index.html
- `data/entities/DE/Federal/geo/inspirethuenende.yaml` -> https://inspire.thuenen.de/html/index.html?SERVICE=CSW&VERSION=2.0.2&REQUEST=GetCapabilities
- `data/entities/DE/Federal/geo/inspirethuenende.yaml` -> https://inspire.thuenen.de/html/index.html?verb=Identify
- `data/entities/ES/ES-CN/geo/catalogoidecanariases.yaml` -> http://catalogo.idecanarias.es/geonetwork/srv/eng/catalog.search
- `data/entities/ES/ES-MD/geo/busconraees.yaml` -> https://dle.rae.es/
- `data/entities/FI/Federal/geo/catalogfmifi.yaml` -> https://paikkatietohakemisto.fi/geonetwork/srv/eng/catalog.search
- `data/entities/FI/Federal/geo/catalogfmifi.yaml` -> https://paikkatietohakemisto.fi/geonetwork/srv/eng/catalog.search?SERVICE=CSW&VERSION=2.0.2&REQUEST=GetCapabilities
- `data/entities/FI/Federal/geo/catalogfmifi.yaml` -> https://paikkatietohakemisto.fi/geonetwork/srv/eng/catalog.search?verb=Identify
- `data/entities/FR/FR-BRE/geo/geobretagnefr.yaml` -> https://geobretagne.fr/datahub/
- `data/entities/FR/Federal/geo/cataloguegeoidedeveloppementdurablegouvfr.yaml` -> https://www.data.gouv.fr/
- `data/entities/FR/Federal/geo/cdgpustrasbgfr.yaml` -> https://data.eost.unistra.fr/CDGP/
- `data/entities/FR/Federal/geo/datasudsgeoirdfr.yaml` -> https://maintenance.ird.fr
- `data/entities/FR/Federal/geo/datasudsgeoirdfr.yaml` -> https://maintenance.ird.fr?SERVICE=CSW&VERSION=2.0.2&REQUEST=GetCapabilities
- `data/entities/FR/Federal/geo/datasudsgeoirdfr.yaml` -> https://maintenance.ird.fr?verb=Identify
- `data/entities/FR/Federal/geo/geodriihmfr.yaml` -> https://cat.indores.fr/geonetwork/driihm/fre/catalog.search#/home?SERVICE=CSW&VERSION=2.0.2&REQUEST=GetCapabilities
- `data/entities/FR/Federal/geo/geodriihmfr.yaml` -> https://cat.indores.fr/geonetwork/driihm/fre/catalog.search#/home?verb=Identify
- `data/entities/IT/IT-52/geo/www502regionetoscanait.yaml` -> http://www502.regione.toscana.it/404/
- `data/entities/NL/Federal/geo/deltaresdataopeneartheu.yaml` -> https://deltares-fairdata.com/
- `data/entities/NL/NL-GR/geo/gegevensknooppuntgroningennl.yaml` -> https://wis77cuan.com/promotion
- `data/entities/PL/PL-30/geo/sippoznanpl.yaml` -> https://sipgeoportal.geopoz.poznan.pl/info/
- `data/entities/SE/Federal/geo/metadatakatalogennaturvardsverketse.yaml` -> https://geodatakatalogen.naturvardsverket.se/geonetwork/srv/swe/catalog.search#/home/metadatakatalogen/srv/api/records
- `data/entities/US/Federal/geo/restorethegulfgov.yaml` -> https://www.restorethegulf.gov
- `data/entities/US/Federal/geo/restorethegulfgov.yaml` -> https://www.restorethegulf.gov?SERVICE=CSW&VERSION=2.0.2&REQUEST=GetCapabilities
- `data/entities/US/Federal/geo/restorethegulfgov.yaml` -> https://www.restorethegulf.gov?verb=Identify
- `data/entities/World/geo/geossregistriesinfo.yaml` -> https://www.geossregistries.info/

## Hosts that fail TLS under requests/certifi but pass with curl

Not broken records. Their endpoints were classified from the curl answer.

- `antarcticdatacenter.mna.it`
- `catalogue-adour-garonne.eaufrance.fr`
- `geo.cdhu.sp.gov.br`
- `geocatalogue.africamuseum.be`
- `geonet.hcmr.gr`
- `gis.uazuay.edu.ec`
- `ide.cim-ttm.pt`
- `idemetadatos.ineter.gob.ni`
- `metadados.geo.mt.gov.br`
- `nodosmetadatos.ineter.gob.ni`
- `teodoor.icg.kfa-juelich.de`

## Hosts that fail TLS under both certifi and curl

- `ant-nz.geodata.nz`
- `catalog.eagme.gr`
- `catalogosnig.dgterritorio.gov.pt`
- `catalogue.geopal.org`
- `data.za-seine.fr`
- `gdi-he.gingko.de`
- `gdi.gajamatrix.de`
- `geodata.lvfo.org`
- `geonetwork.cianjurkab.go.id`
- `geonetwork.inogs.it`
- `geonetwork.ogs.trieste.it`
- `geonetworksiam.invemar.org.co`
- `geossb.gouv.sn`
- `inspire.customers.mapex.bg`
- `landsaf2.ipma.pt`
- `metadata.hidrografico.pt`
- `metadata.savegreen.at`
- `metadatos.serfor.gob.pe`
- `metadatos.snia.gub.uy`
- `mgeonetwork.ogs.it`
- `services.mspdata.eu`
- `sigstat.ansd.sn`
- `www.cigalsace.org`
- `www.metadados.segeth.df.gov.br`

## Hosts that answer 403 to the probe

- `adaptamed.agenciamedioambienteyagua.es`
- `catalog.sarig.sa.gov.au`
- `catalogue.eatlas.org.au`
- `catalogue.parcnational.fr`
- `cecoldo.dimar.mil.co`
- `data.ofb.fr`
- `dataportal.pauwes.dz`
- `download.geoportal.gov.gi`
- `eatlas.org.au`
- `geo.cdhu.sp.gov.br`
- `geo.correo.com.uy`
- `geo.stat.gov.pl`
- `geocatalogue.africamuseum.be`
- `geometadaten.lfrz.at`
- `geomis.geoportal-th.de`
- `geonetwork-gambia.mahacenter.com`
- `geonetwork-ghana.mahacenter.com`
- `geonetwork.ar-tel.it`
- `geonetwork.humboldt.org.co`
- `geonetwork.miem.gub.uy`
- `geonetwork.minambiente.gov.co`
- `geonetwork.parquesnacionales.gov.co`
- `geonetwork.tcero.tc.br`
- `geonodeide.santarosa.gob.ar`
- `geoportal-stnmt.tphcm.gov.vn`
- `geoportal.fontierras.gob.gt`
- `geoportal.sinap.hn`
- `icr.opp.gub.uy`
- `ide.concordia.gob.ar`
- `ideadif.adif.es`
- `inpn-inspire.mnhn.fr`
- `mapas.mda.gov.br`
- `metadadosgeo.ibge.gov.br`
- `metadata.dcjm.be`
- `metadata.sanbi.org`
- `metadata.vlaanderen.be`
- `metadatos.miem.gub.uy`
- `msdi.data.gov.mt`
- `nodoide.catamarca.gob.ar`
- `prd.sibbr.rnp.br`
- `prostor.celje.si`
- `prostor.maribor.si`
- `w3.paca.inrae.fr`
- `www.obs-omere.org`
- `www.paikkatietohakemisto.fi`

## Unreachable hosts (timeout, DNS or connection error)

- `206.12.92.143`
- `agroenvgeo.data.inra.fr`
- `apsac.ap.gov.in`
- `be-basic.citg.tudelft.nl`
- `cartographie.afbiodiversite.fr`
- `catalog.opgc.uca.fr`
- `catalog.zamg.ac.at`
- `catalogo-irig.madeira.gov.pt`
- `catalogo.collect.pde.gov.mz`
- `catalogue-portal.aodn.org.au`
- `catalogue-temperatereefbase.imas.utas.edu.au`
- `catalogue-terresolide.ipgp.fr`
- `catalogue.arctic-sdi.org`
- `catalogue.cdata.cerema.fr`
- `catalogue.datara.gouv.fr`
- `catalogue.mrn.gouv.qc.ca`
- `catalogue.safernaq.fr`
- `chimecvcat.planetek.it`
- `cigalsace.fr`
- `cipres-bk.tandil.gov.ar`
- `cmems-catalog-ro.cls.fr`
- `csw.ceda.ac.uk`
- `dadosabertos.praiagrande.sp.gov.br`
- `data.airbreizh.asso.fr`
- `data.bristol.gov.uk`
- `data.cote.labex.u-bordeaux.fr`
- `data.madatlas.mg`
- `data.umr-lisah.fr`
- `datacore-gn.unepgrid.ch`
- `dataportal.pauwes.dz`
- `daten.zef.de`
- `dc.niwa.co.nz`
- `demo.gvsigonline.com`
- `dev-metashare.maps.vic.gov.au`
- `dpth.getmap.gr`
- `dynids.toulouse.inrae.fr`
- `ecudo.pgi.gov.pl`
- `eugrant.io-bas.bg`
- `eusbiographies.engineering.ubc.ca`
- `gcat.novascotia.ca`
- `gdi-geonetwork.prod.se.ble.de`
- `gdi.berlin.de`
- `gdi.fli.de`
- `gdk.gdi-de.org`
- `geo-01.innovacion.gob.pa`
- `geo.agglo-pvm.fr`
- `geo.otass.gob.pe`
- `geo.zaanstad.nl`
- `geoadmin.agroindustria.gob.ar`
- `geocat.semide.net`
- `geocatalog.rosa.ro`
- `geocatalogue.crige-paca.org`
- `geodata.icmyl.unam.mx`
- `geon.ccdrc.pt`
- `geonedd.environnement.gov.ma`
- `geonetwork-french-tunaatlas.d4science.org`
- `geonetwork-iotcss3.d4science.org`
- `geonetwork-siageo.mma.gov.br`
- `geonetwork.alpinesoils.eu`
- `geonetwork.apps.aims.gov.au`
- `geonetwork.bioinfo.szn.it`
- `geonetwork.casaccia.enea.it`
- `geonetwork.data.nhi.nu`
- `geonetwork.fao.org`
- `geonetwork.filo.uba.ar`
- `geonetwork.geoplatform.gov`
- `geonetwork.luke.fi`
- `geonetwork.marvlis.aodn.org.au`
- `geonetwork.nextdataproject.it`
- `geonetwork.sanbenito.gob.ar`
- `geonetwork.tasikmalayakota.go.id`
- `geonetwork.ufz.de`
- `geonetwork2-tunaatlas.d4science.org`
- `geoportal.kukarkab.go.id`
- `geoportal.regionamazonas.gob.pe`
- `geoportal.rks-gov.net`
- `georchestra.ac-corse.fr`
- `georchestra.archiseine.metis.upmc.fr`
- `geoserver.isciences.com`
- `geosunass.sunass.gob.pe`
- `geothermcatalog.igg.cnr.it`
- `gis.satellite.dvo.ru`
- `gis.tigdvo.ru`
- `ide-cigeobio.conicet.gob.ar`
- `ide.bienestar.gob.mx`
- `ide.moreno.gob.ar`
- `ide.regionmadrededios.gob.pe`
- `ide.siia.gov.ar`
- `ide.ucuenca.edu.ec`
- `idecyl.jcyl.es`
- `idef.formosa.gob.ar`
- `idem.dhn.mar.mil.br`
- `idg-tetis.teledetection.fr`
- `ids-bas-portail.nancy.inra.fr`
- `inde.dados.al.gov.br`
- `indores-tmp.in2p3.fr`
- `infogeo.ct-corse.fr`
- `infomar.cedex.es`
- `inspire.gios.gov.pl`
- `inspire.igr.ro`
- `inspiredata.swansea.gov.uk`
- `kartenn.region-bretagne.fr`
- `kueno.io-warnemuende.de`
- `land.copernicus.vgt.vito.be`
- `locationmetadataeditor.data.gov.uk`
- `mapas.almendralejo.es`
- `mapasriocuarto.gob.ar`
- `mapy2.natur.cuni.cz`
- `metadados-projs.cnpm.embrapa.br`
- `metadados.ide.ba.gov.br`
- `metadados.inde.gov.br`
- `metadados.seduh.df.gov.br`
- `metadadosozmundi.osasco.sp.gov.br`
- `metadane.lckc.giap.pl`
- `metadane.podgik.pl`
- `metadane.zpl.powiat.pl`
- `metadata.atkinsgeospatial.com`
- `metadata.mica-project.eu`
- `metadata.vngeoportal.gov.vn`
- `metadatos.anm.gov.co`
- `metadatos.icde.gov.co`
- `metadatos.ingemmet.gob.pe`
- `metadatos.regioncajamarca.gob.pe`
- `metadatosgeograficos.sernanp.gob.pe`
- `metadonnees.agglo-accm.fr`
- `metapodaci.zavodzpr-sa.ba`
- `moigeonetwork.mu`
- `nautilus.hidromod.com`
- `ngdckenyacatalogue.bgs.ac.uk`
- `nsdi.kg`
- `observatorioambiental.sanjuan.gob.ar`
- `oeiras30mais.municipia.pt`
- `onegeology-geonetwork.brgm.fr`
- `opendata.gaiurb.pt`
- `panaceacatalogue.adabyron.uma.es`
- `panthro.microlab.ntua.gr`
- `peigeo.re`
- `radaronraia.inesctec.pt`
- `ri.atmosfera.unam.mx`
- `rig.tucuman.gov.ar`
- `sdg.ruc.dk`
- `seaportal.vodic.vn`
- `services.terrascope.be`
- `sig.hauteloire.fr`
- `sig.mun-trofa.pt`
- `sigyhd.cchs.csic.es`
- `sipam.gov.pl`
- `sit.umtychy.pl`
- `sjoa.niva.no`
- `tcode.tinro.ru`
- `thredds.oreme.org`
- `ubsmdc.sfb1502.de`
- `uniatmos.unam.mx`
- `uwwtd.oieau.fr`
- `vmdp.deakin.edu.au`
- `webgis.igg.ac.mn`
- `wis-geo.hidmet.gov.rs`
- `www.aogeo-ocean-data-network-portal.net`
- `www.geoagglo-thionville.fr`
- `www.geonorge.no`
- `www.iden-geoportal.uc.pt`
- `www.mapama.gob.es`
- `www.medellin.gov.co`
- `www.modis.cnptia.embrapa.br`
- `www.opendatanetwork.it`
- `www.santafe.gov.ar`
