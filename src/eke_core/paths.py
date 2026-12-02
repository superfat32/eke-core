"""Select complete directed evidence paths within a measured evidence budget."""
def handoff(base,paths,rows,count,required_hops,budget,source_type,observed_type):
    if required_hops<1 or source_type!=observed_type:
        return base,'missing applicable source'
    if any(len(p)>=required_hops and all(k in base.get('rows',{}) for k in p) for p in base.get('paths',[])):
        return base,'complete registered path already supplied'
    for path in paths:
        if len(path)<required_hops or not all(k in rows for k in path):continue
        data={**base,'rows':dict(base.get('rows',{})),'paths':[*base.get('paths',[]),list(path)]}
        data['rows'].update({k:rows[k] for k in path})
        if count(data)<=budget:return data,'added complete source path'
    return base,'no complete path within budget'
