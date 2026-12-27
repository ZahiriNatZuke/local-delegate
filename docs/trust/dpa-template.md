# Data Processing Agreement (template)

> **DRAFT — pending maintainer review; not legal advice.** Have a lawyer adapt it to the applicable
> law before using it.

Between `[Customer]` ("Controller") and `[Maintainer]` ("Processor"), effective `[Date]`.

## 0. When this agreement is needed

`local-delegate` is software that the Controller runs on its own machines. Using it does not by itself
make `[Maintainer]` process any data of the Controller (see the
[Security](../wiki/Security.en.md) page). This agreement applies only if `[Maintainer]` is given
access to personal data while providing an agreed service (for example support or deployment),
described in Annex 1. Without such a service, it has no object.

## 1. Subject and duration

The Processor processes personal data only to provide the service in Annex 1, for the term of that
service.

## 2. Instructions

The Processor acts only on documented instructions of the Controller, and tells the Controller if it
believes an instruction breaks applicable data protection law.

## 3. Confidentiality

Anyone acting for the Processor who has access to the data is bound by confidentiality.

## 4. Security measures

Measures for the service are listed in Annex 2. Properties of the software, and their limits, are
described in the [Security](../wiki/Security.en.md) page and the
[questionnaire](vsaq.md). The Processor holds no security certification and offers no guaranteed
response times unless Annex 1 says so.

The Controller remains responsible for its machines, the configuration of the software, the backend
it connects, its AI client and that client's model provider, and the local log files.

## 5. Sub-processors

The Processor engages no sub-processor without the Controller's prior written authorisation. Those
authorised are listed in Annex 3. Services the Controller chooses and configures itself (model
providers, backends) are not sub-processors of the Processor.

## 6. Data subject rights and assistance

The Processor helps the Controller, as far as reasonable, to answer requests from data subjects and
to meet its obligations on security, breach notification and impact assessments.

## 7. Personal data breaches

The Processor notifies the Controller without undue delay, and within `[Number]` hours (the maintainer's
intended term for paying customers is 72), after becoming
aware of a breach affecting data processed under this agreement, with the information available.

## 8. Return and deletion

At the end of the service the Processor deletes or returns the personal data, at the Controller's
choice, unless the law requires keeping it, and confirms it in writing.

## 9. Information and audits

The Processor provides the information needed to show compliance with this agreement and allows
audits on reasonable notice, at the Controller's cost, at most `[Number]` per year.

## 10. International transfers

The Processor does not transfer the data outside `[Territory]` without the Controller's written
authorisation and a valid transfer mechanism.

## 11. Liability, governing law

As set out in `[Main agreement]`. Governing law: `[Jurisdiction]`.

## Annex 1 — Processing

| Item | Value |
| --- | --- |
| Service | `[Description]` |
| Categories of data subjects | `[Categories]` |
| Categories of personal data | `[Categories]` |
| Special categories | `[None / list]` |
| Purpose and nature | `[Purpose]` |
| Duration | `[Duration]` |

## Annex 2 — Security measures of the service

`[Measures agreed for this service, e.g. how access is granted and revoked, how files are exchanged
and where they are stored.]`

## Annex 3 — Authorised sub-processors

| Name | Function | Location |
| --- | --- | --- |
| `[None]` | | |

## Signatures

`[Customer]` — name, role, date, signature.

`[Maintainer]` — name, role, date, signature.
