"""Pure projection of outstanding recipe requirements. Historical records are immutable."""
from collections import Counter

def project(stage, logs, closed=False, replacement=None):
    used=Counter()
    logged=sum(x['count'] for x in logs)
    for log in logs: used.update(log['consumed'])
    guide=stage['materials']+stage['ingredients']
    if replacement:
        # The replacement is an estimate of outstanding work as of the last
        # confirmed edit. Undoing an earlier log adds its crafts back.
        left=max(0,replacement['remainingCrafts']+replacement['anchorLogged']-logged)
        chosen={'key':replacement['key'],'name':replacement['name'],'perCraft':replacement['slots']}
        planned={i['key']:i['perCraft']*left for i in stage['materials']}
        planned[chosen['key']]=left*chosen['perCraft']
        totals=Counter(used); totals.update(planned)
        names={i['key']:i['name'] for i in guide}
        names[chosen['key']]=chosen['name']
        for log in logs:
            if log.get('ingredientName') and log.get('ingredient'):
                names[log['ingredient']]=log['ingredientName']
        remaining={k:0 if closed else planned.get(k,0) for k in totals}
        ingredients=[{**chosen,'total':totals[chosen['key']]}]
        materials=[{**i,'total':totals[i['key']]} for i in stage['materials']]
        visible={**stage,'crafts':max(logged,replacement['anchorLogged']+replacement['remainingCrafts']),
                 'materials':materials,'ingredients':ingredients,'guideIngredients':stage['ingredients'],
                 'guideCrafts':stage['crafts'],'substitution':replacement,
                 'remainingCrafts':0 if closed else left}
    else:
        totals=Counter({i['key']:i['total'] for i in guide})
        names={i['key']:i['name'] for i in guide}
        remaining={k:max(0,n-used[k]) for k,n in totals.items()}
        # When restoring the guide, each craft recorded against a substituted
        # recipe still represents completed work. Retire six guide slots per
        # optimized craft, crediting actual guide ingredients first. Ordinary
        # historical logs retain the old exact-input behavior.
        edited=[x for x in logs if x.get('optimized')]
        if edited:
            keys=[i['key'] for i in stage['ingredients']]
            ordinary=Counter()
            for log in logs:
                if not log.get('optimized'): ordinary.update(log['consumed'])
            for k in keys:remaining[k]=max(0,totals[k]-ordinary[k])
            for log in edited:
                budget=6*log['count']
                for k in sorted(keys,key=lambda k:k!=log.get('ingredient')):
                    n=min(budget,remaining[k]);remaining[k]-=n;budget-=n
                    if not budget:break
        if closed:remaining={k:0 for k in totals}
        visible={**stage,'remainingCrafts':0 if closed else max(0,stage['crafts']-logged)}
    visible.update(logged=logged,closed=closed,remaining=remaining)
    return visible,totals,names
